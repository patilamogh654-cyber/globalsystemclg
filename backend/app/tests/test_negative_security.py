from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from types import SimpleNamespace

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.config import settings
from app.main import app
from app.models import (
    AgentApproval,
    AgentApprovalStatus,
    AuditLog,
    Client,
    Project,
    Requirement,
    Subscription,
)
from app.services.agent_tools import (
    compare_months,
    get_invoices,
    get_overdue_invoices,
    get_usage_by_month,
)
from app.services.billing_analyst import TOOL_REGISTRY as BILLING_TOOL_REGISTRY
from app.services.collections_agent import TOOL_REGISTRY as COLLECTIONS_TOOL_REGISTRY
from app.services.auth_service import reset_login_rate_limiter
from scripts.reseed import DEMO_PASSWORD, reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"

ROLE_EMAILS = {
    "Admin": "aarav.mehta@globalsystem.local",
    "PM": "priya.nair@globalsystem.local",
    "Developer": "ananya.sharma@globalsystem.local",
    "Finance": "neha.deshmukh@globalsystem.local",
}
ALL_ROLES = tuple(ROLE_EMAILS)

ROLE_ROUTE_MATRIX: list[tuple[str, str, dict | None, tuple[str, ...]]] = [
    ("GET", "/auth/me", None, ALL_ROLES),
    ("GET", "/employees", None, ("Admin",)),
    ("POST", "/employees", {"name": "Matrix User", "email": "matrix@example.test", "password": "matrix-password", "role_id": 1}, ("Admin",)),
    ("PATCH", "/employees/{employee_id}", {"name": "Missing Employee"}, ("Admin",)),
    ("GET", "/clients", None, ALL_ROLES),
    ("POST", "/clients", {"name": "Matrix Client", "contact_name": "Matrix Contact", "contact_email": "matrix-client@example.test"}, ("Admin", "PM")),
    ("PATCH", "/clients/{client_id}", {"name": "Missing Client"}, ("Admin", "PM")),
    ("GET", "/client-systems", None, ("Admin", "PM", "Developer", "Finance")),
    ("POST", "/client-systems", {"client_id": 1, "name": "Matrix System", "type": "ERP"}, ("Admin", "PM")),
    ("PATCH", "/client-systems/{system_id}", {"name": "Missing System"}, ("Admin", "PM")),
    ("GET", "/projects", None, ("Admin", "PM", "Developer")),
    ("POST", "/projects", {"client_system_id": 1, "name": "Matrix Project"}, ("Admin",)),
    ("PATCH", "/projects/{project_id}/stage", {"stage": "planning"}, ("Admin", "PM")),
    ("GET", "/requirements", None, ("Admin", "PM", "Developer")),
    ("POST", "/requirements", {"project_id": 1, "title": "Matrix Requirement"}, ("Admin", "PM", "Developer")),
    ("PATCH", "/requirements/{requirement_id}/status", {"status": "approved"}, ("Admin", "PM")),
    ("GET", "/subscriptions", None, ALL_ROLES),
    ("POST", "/subscriptions", {"client_id": 1, "billing_unit": "matrix-unit", "rate": 1}, ("Admin", "Finance")),
    ("PATCH", "/subscriptions/{subscription_id}", {"rate": 2}, ("Admin", "Finance")),
    ("GET", "/usage-records", None, ALL_ROLES),
    ("POST", "/usage-records", {"subscription_id": 1, "quantity": 1, "recorded_date": "2026-12-01"}, ("Admin", "Finance")),
    ("PATCH", "/usage-records/{record_id}", {"quantity": 2}, ("Admin", "Finance")),
    ("GET", "/invoices", None, ALL_ROLES),
    ("POST", "/invoices/generate", {"subscription_id": 1, "period_start": "2027-01-01", "period_end": "2027-01-31"}, ("Admin", "Finance")),
    ("GET", "/dashboard/summary", None, ALL_ROLES),
    ("POST", "/agents/billing-analyst/ask", {"question": "Summarize billing"}, ALL_ROLES),
    ("POST", "/agents/requirements/propose", {"project_id": 1, "prompt": "Matrix proposal"}, ("Admin", "PM", "Developer")),
    ("GET", "/agents/requirements/approvals", None, ("Admin", "PM", "Developer")),
    ("POST", "/agents/requirements/approvals/{approval_id}/decide", {"decision": "approved"}, ("Admin", "PM")),
    ("POST", "/agents/collections/review", None, ("Admin", "Finance")),
    ("POST", "/agents/collections/approvals/{approval_id}/decide", {"decision": "approved"}, ("Admin", "Finance")),
    ("GET", "/audit-logs", None, ("Admin",)),
]


@pytest.fixture()
def security_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, Path, sessionmaker[Session]], None, None]:
    reset_login_rate_limiter()
    db_path = tmp_path / "test_security.db"
    db_url = f"sqlite:///{db_path}"

    alembic_cfg = Config(str(ALEMBIC_INI))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    with TestingSessionLocal() as session:
        reseed(session)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, db_path, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _login(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/auth/login",
        json={"email": email, "password": DEMO_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _assert_safe_error_body(resp) -> None:
    text = resp.text.casefold()
    assert "password_hash" not in text
    assert "traceback" not in text
    assert "stack trace" not in text


def test_every_protected_route_returns_401_without_or_with_tampered_token(
    security_env: tuple[TestClient, Path, sessionmaker[Session]],
) -> None:
    client, _, _ = security_env
    admin_headers = _login(client, "aarav.mehta@globalsystem.local")
    tampered_headers = {"Authorization": f"{admin_headers['Authorization'][:-4]}xxxx"}

    protected_routes: list[tuple[str, str, dict | None]] = [
        ("GET", "/auth/me", None),
        ("GET", "/employees", None),
        ("POST", "/employees", {"name": "X", "email": "x@x.com", "password": "p", "role_id": 1}),
        ("PATCH", "/employees/1", {"name": "X"}),
        ("GET", "/clients", None),
        ("POST", "/clients", {"name": "X", "contact_name": "Y", "contact_email": "y@y.com"}),
        ("PATCH", "/clients/1", {"name": "X"}),
        ("GET", "/client-systems", None),
        ("POST", "/client-systems", {"client_id": 1, "name": "S", "type": "ERP"}),
        ("PATCH", "/client-systems/1", {"name": "S"}),
        ("GET", "/projects", None),
        ("POST", "/projects", {"client_system_id": 1, "name": "P"}),
        ("PATCH", "/projects/1/stage", {"stage": "testing"}),
        ("GET", "/requirements", None),
        ("POST", "/requirements", {"project_id": 1, "title": "R"}),
        ("PATCH", "/requirements/1/status", {"status": "approved"}),
        ("GET", "/subscriptions", None),
        ("POST", "/subscriptions", {"client_id": 1, "billing_unit": "u", "rate": 1}),
        ("PATCH", "/subscriptions/1", {"rate": 2}),
        ("GET", "/usage-records", None),
        ("POST", "/usage-records", {"subscription_id": 1, "quantity": 1, "recorded_date": "2026-12-01"}),
        ("PATCH", "/usage-records/1", {"quantity": 2}),
        ("GET", "/invoices", None),
        ("POST", "/invoices/generate", {"subscription_id": 1, "period_start": "2026-12-01", "period_end": "2026-12-31"}),
        ("GET", "/dashboard/summary", None),
        ("POST", "/agents/billing-analyst/ask", {"question": "hi"}),
        ("POST", "/agents/requirements/propose", {"project_id": 1, "prompt": "hi"}),
        ("POST", "/agents/requirements/approvals/1/decide", {"decision": "approved"}),
        ("POST", "/agents/collections/review", None),
        ("POST", "/agents/collections/approvals/1/decide", {"decision": "approved"}),
        ("GET", "/audit-logs", None),
    ]

    for method, path, body in protected_routes:
        for headers in ({}, tampered_headers):
            resp = client.request(method, path, json=body, headers=headers)
            assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"
            _assert_safe_error_body(resp)


def test_all_protected_routes_reject_missing_tampered_and_expired_tokens(
    security_env: tuple[TestClient, Path, sessionmaker[Session]],
) -> None:
    client, _, _ = security_env
    expired_token = jwt.encode(
        {
            "sub": "1",
            "role": "Admin",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.JWT_SECRET,
        algorithm="HS256",
    )
    invalid_headers = (
        {},
        {"Authorization": "Bearer invalid.signature.token"},
        {"Authorization": f"Bearer {expired_token}"},
    )

    protected_operations = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method, operation in operations.items()
        if method.lower() in {"get", "post", "put", "patch", "delete"}
        and operation.get("security")
    }
    matrix_operations = {(method, path) for method, path, _, _ in ROLE_ROUTE_MATRIX}
    assert matrix_operations == protected_operations

    for method, route_path, body, _allowed_roles in ROLE_ROUTE_MATRIX:
        path = re.sub(r"\{[^}]+\}", "99999", route_path)
        for headers in invalid_headers:
            response = client.request(method, path, json=body, headers=headers)
            assert response.status_code == 401, (
                f"{method} {route_path} returned {response.status_code} "
                f"for invalid auth headers {headers}"
            )
            _assert_safe_error_body(response)


def test_every_protected_route_matches_the_documented_role_matrix(
    security_env: tuple[TestClient, Path, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _ = security_env
    role_headers = {
        role: _login(client, email)
        for role, email in ROLE_EMAILS.items()
    }

    monkeypatch.setattr(
        "app.routes.agents.run_billing_analyst",
        lambda *_args, **_kwargs: {
            "answer": "Test answer",
            "loops": 1,
            "tools_called": [],
        },
    )
    monkeypatch.setattr(
        "app.routes.agents.propose_requirement_with_agent",
        lambda *_args, **_kwargs: SimpleNamespace(
            id=99999,
            agent_name="requirements_agent",
            proposed_data={"project_id": 1, "title": "Matrix proposal", "description": "Test"},
            status="pending",
            created_at=datetime.now(timezone.utc),
            decided_by=None,
            decided_at=None,
            created_requirement_id=None,
            audit_log_id=None,
        ),
    )
    monkeypatch.setattr(
        "app.routes.agents.review_collections_with_agent",
        lambda *_args, **_kwargs: [],
    )

    failures: list[str] = []
    for method, route_path, payload, allowed_roles in ROLE_ROUTE_MATRIX:
        path = re.sub(r"\{[^}]+\}", "99999", route_path)
        for role, headers in role_headers.items():
            body = dict(payload) if payload is not None else None
            if route_path == "/employees" and body is not None:
                body["email"] = f"matrix-{role.lower()}@example.test"
            elif route_path == "/clients" and body is not None:
                body["name"] = f"Matrix Client {role}"
                body["contact_email"] = f"matrix-{role.lower()}@example.test"
            elif route_path == "/client-systems" and body is not None:
                body["name"] = f"Matrix System {role}"
            elif route_path == "/projects" and body is not None:
                body["name"] = f"Matrix Project {role}"
            elif route_path == "/requirements" and body is not None:
                body["title"] = f"Matrix Requirement {role}"

            response = client.request(method, path, json=body, headers=headers)
            if role in allowed_roles:
                if method == "GET":
                    expected_status = 200
                elif method == "PATCH":
                    expected_status = 404
                elif route_path == "/agents/billing-analyst/ask":
                    expected_status = 200
                elif route_path in {
                    "/agents/requirements/approvals/{approval_id}/decide",
                    "/agents/collections/approvals/{approval_id}/decide",
                }:
                    expected_status = 404
                else:
                    expected_status = 201
                if response.status_code != expected_status:
                    failures.append(
                        f"{method} {route_path} as {role}: "
                        f"expected {expected_status}, got {response.status_code}: {response.text}"
                    )
            elif response.status_code != 403:
                failures.append(
                    f"{method} {route_path} as {role}: "
                    f"expected 403, got {response.status_code}: {response.text}"
                )
            try:
                _assert_safe_error_body(response)
            except AssertionError as exc:
                failures.append(f"{method} {route_path} as {role}: {exc}")

    assert not failures, "\n".join(failures)


def test_every_role_restricted_route_returns_403_for_wrong_role(
    security_env: tuple[TestClient, Path, sessionmaker[Session]],
) -> None:
    client, _, _ = security_env
    pm_headers = _login(client, "priya.nair@globalsystem.local")
    dev_headers = _login(client, "ananya.sharma@globalsystem.local")
    fin_headers = _login(client, "neha.deshmukh@globalsystem.local")

    forbidden_cases: list[tuple[str, str, dict | None, dict[str, str]]] = [
        ("GET", "/employees", None, pm_headers),
        ("POST", "/employees", {"name": "X", "email": "x@x.com", "password": "p", "role_id": 1}, pm_headers),
        ("PATCH", "/employees/1", {"name": "X"}, fin_headers),
        ("POST", "/clients", {"name": "X", "contact_name": "Y", "contact_email": "y@y.com"}, dev_headers),
        ("PATCH", "/clients/1", {"name": "X"}, fin_headers),
        ("POST", "/client-systems", {"client_id": 1, "name": "S", "type": "ERP"}, dev_headers),
        ("PATCH", "/client-systems/1", {"name": "S"}, fin_headers),
        ("POST", "/projects", {"client_system_id": 1, "name": "P"}, dev_headers),
        ("PATCH", "/projects/1/stage", {"stage": "testing"}, dev_headers),
        ("POST", "/requirements", {"project_id": 1, "title": "R"}, fin_headers),
        ("PATCH", "/requirements/1/status", {"status": "approved"}, dev_headers),
        ("POST", "/subscriptions", {"client_id": 1, "billing_unit": "u", "rate": 1}, pm_headers),
        ("PATCH", "/subscriptions/1", {"rate": 2}, dev_headers),
        ("POST", "/usage-records", {"subscription_id": 1, "quantity": 1, "recorded_date": "2026-12-01"}, pm_headers),
        ("PATCH", "/usage-records/1", {"quantity": 2}, dev_headers),
        ("POST", "/invoices/generate", {"subscription_id": 1, "period_start": "2026-12-01", "period_end": "2026-12-31"}, pm_headers),
        ("POST", "/agents/requirements/propose", {"project_id": 1, "prompt": "hi"}, fin_headers),
        ("POST", "/agents/requirements/approvals/1/decide", {"decision": "approved"}, dev_headers),
        ("POST", "/agents/collections/review", None, pm_headers),
        ("POST", "/agents/collections/approvals/1/decide", {"decision": "approved"}, dev_headers),
    ]

    for method, path, body, headers in forbidden_cases:
        resp = client.request(method, path, json=body, headers=headers)
        assert resp.status_code == 403, f"{method} {path} returned {resp.status_code}"
        _assert_safe_error_body(resp)


def test_agent_registries_contain_no_write_capable_tools() -> None:
    assert set(BILLING_TOOL_REGISTRY.keys()) == {
        "get_usage_by_month",
        "get_invoices",
        "compare_months",
    }
    assert list(BILLING_TOOL_REGISTRY.values()) == [
        get_usage_by_month,
        get_invoices,
        compare_months,
    ]
    assert set(COLLECTIONS_TOOL_REGISTRY.keys()) == {"get_overdue_invoices"}
    assert list(COLLECTIONS_TOOL_REGISTRY.values()) == [get_overdue_invoices]


def test_error_responses_never_leak_password_hash_or_stack_trace(
    security_env: tuple[TestClient, Path, sessionmaker[Session]],
) -> None:
    client, _, _ = security_env
    admin_headers = _login(client, "aarav.mehta@globalsystem.local")

    responses = [
        client.post("/auth/login", json={"email": "aarav.mehta@globalsystem.local", "password": "bad"}),
        client.patch("/employees/99999", json={"name": "Missing"}, headers=admin_headers),
        client.patch("/projects/1/stage", json={"stage": "released"}, headers=admin_headers),
        client.patch("/projects/1/stage", json={"stage": "bogus"}, headers=admin_headers),
        client.post("/client-systems", json={"client_id": 99999, "name": "Bad", "type": "ERP"}, headers=admin_headers),
    ]
    for resp in responses:
        assert resp.status_code >= 400
        _assert_safe_error_body(resp)


def test_unhandled_api_exception_returns_safe_error_body(
    security_env: tuple[TestClient, Path, sessionmaker[Session]],
) -> None:
    @app.get("/_test/unhandled-error")
    def unhandled_error_route() -> None:
        raise RuntimeError("internal test stack detail")

    test_route = next(
        route for route in app.router.routes
        if getattr(route, "path", None) == "/_test/unhandled-error"
    )
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/_test/unhandled-error")

        assert response.status_code == 500
        assert response.json() == {"detail": "Internal server error"}
        _assert_safe_error_body(response)
    finally:
        app.router.routes.remove(test_route)
        app.openapi_schema = None


def test_agent_approvals_survive_simulated_process_restart_and_write_audit_logs(
    security_env: tuple[TestClient, Path, sessionmaker[Session]],
) -> None:
    client, db_path, session_factory = security_env
    admin_headers = _login(client, "aarav.mehta@globalsystem.local")

    with session_factory() as session:
        client_id = session.scalar(select(Client.id))
        project_id = session.scalar(select(Project.id))
        sub_id = session.scalar(select(Subscription.id))
        req_id = session.scalar(select(Requirement.id))
        assert all(x is not None for x in (client_id, project_id, sub_id, req_id))

        pending = AgentApproval(
            agent_name="requirements_agent",
            proposed_data={"project_id": project_id, "title": "Restart Safe", "description": "Persisted"},
            status=AgentApprovalStatus.PENDING.value,
        )
        session.add(pending)
        session.commit()
        approval_id = pending.id

    # Simulate process restart with a brand new SQLAlchemy engine and session
    fresh_engine = create_engine(f"sqlite:///{db_path}", future=True)
    try:
        with Session(fresh_engine) as fresh_session:
            reloaded = fresh_session.get(AgentApproval, approval_id)
            assert reloaded is not None
            assert reloaded.status == "pending"
            assert reloaded.proposed_data["title"] == "Restart Safe"
    finally:
        fresh_engine.dispose()

    # Verify write_audit() records entries across every domain write operation
    assert client.patch(f"/clients/{client_id}", json={"status": "active"}, headers=admin_headers).status_code == 200
    assert client.patch(f"/projects/{project_id}/stage", json={"stage": "testing"}, headers=admin_headers).status_code == 200
    assert client.patch(f"/requirements/{req_id}/status", json={"status": "approved"}, headers=admin_headers).status_code == 200
    assert (
        client.post(
            "/invoices/generate",
            json={"subscription_id": sub_id, "period_start": "2026-12-01", "period_end": "2026-12-31"},
            headers=admin_headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/agents/requirements/approvals/{approval_id}/decide",
            json={"decision": "approved"},
            headers=admin_headers,
        ).status_code
        == 200
    )

    with session_factory() as session:
        actions = set(session.scalars(select(AuditLog.action)).all())
        assert {
            "client_updated",
            "project_stage_updated",
            "requirement_status_updated",
            "invoice_generated",
            "requirement_approval_approved",
        }.issubset(actions)
