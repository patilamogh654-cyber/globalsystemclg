from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.main import app
from app.models import AgentApproval, AuditLog, Invoice, InvoiceStatus
from app.services.agent_tools import get_overdue_invoices
from app.services.collections_agent import TOOL_REGISTRY
from scripts.reseed import DEMO_PASSWORD, reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def collections_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    db_path = tmp_path / "test_collections_agent.db"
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
            yield client, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


class _MockCollectionsLLM:
    def invoke(self, messages) -> SimpleNamespace:
        system_text = str(messages[0].content)
        if "Analyze" in system_text:
            return SimpleNamespace(content="Invoice is past due for September period.")
        return SimpleNamespace(
            content="Dear Prudent Clothing, please remit payment for your overdue invoice."
        )


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/auth/login",
        json={"email": email, "password": DEMO_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_collections_review_creates_pending_approval_per_overdue_invoice_and_approve_writes_audit_log(
    collections_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = collections_env
    fin_headers = _auth_headers(client, "neha.deshmukh@globalsystem.local")
    pm_headers = _auth_headers(client, "priya.nair@globalsystem.local")

    with session_factory() as session:
        overdue_count = session.scalar(
            select(func.count(Invoice.id)).where(
                Invoice.status == InvoiceStatus.OVERDUE.value
            )
        )
        assert overdue_count == 1

    # PM cannot trigger collections review
    assert client.post("/agents/collections/review", headers=pm_headers).status_code == 403

    with patch(
        "app.services.collections_agent.build_default_llm",
        return_value=_MockCollectionsLLM(),
    ):
        review_resp = client.post("/agents/collections/review", headers=fin_headers)

    assert review_resp.status_code == 201
    approvals = review_resp.json()
    assert len(approvals) == overdue_count == 1
    approval = approvals[0]
    assert approval["status"] == "pending"
    assert approval["agent_name"] == "collections_agent"
    assert "overdue" in approval["proposed_data"]["reminder_text"].lower()

    with session_factory() as session:
        assert session.scalar(select(func.count(AuditLog.id))) == 0
        assert session.scalar(select(func.count(AgentApproval.id))) == 1

    # PM cannot decide collections approvals
    assert (
        client.post(
            f"/agents/collections/approvals/{approval['id']}/decide",
            json={"decision": "approved"},
            headers=pm_headers,
        ).status_code
        == 403
    )

    decide_resp = client.post(
        f"/agents/collections/approvals/{approval['id']}/decide",
        json={"decision": "approved"},
        headers=fin_headers,
    )
    assert decide_resp.status_code == 200
    decided = decide_resp.json()
    assert decided["status"] == "approved"
    assert decided["audit_log_id"] is not None

    with session_factory() as session:
        audit_rows = list(session.scalars(select(AuditLog)).all())
        assert len(audit_rows) == 1
        assert audit_rows[0].action == "collection_reminder_approved"
        assert audit_rows[0].entity_type == "invoice"
        assert audit_rows[0].entity_id == approval["proposed_data"]["invoice_id"]


def test_collections_agent_tool_registry_has_zero_write_tools() -> None:
    assert set(TOOL_REGISTRY.keys()) == {"get_overdue_invoices"}
    assert list(TOOL_REGISTRY.values()) == [get_overdue_invoices]
    forbidden_prefixes = ("create", "update", "delete", "generate", "patch", "post", "send", "write")
    for name in TOOL_REGISTRY:
        assert not name.startswith(forbidden_prefixes)
