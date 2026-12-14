from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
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
    text = resp.text
    assert "password_hash" not in text
    assert "Traceback" not in text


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
    ]

    for method, path, body in protected_routes:
        for headers in ({}, tampered_headers):
            resp = client.request(method, path, json=body, headers=headers)
            assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"
            _assert_safe_error_body(resp)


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
