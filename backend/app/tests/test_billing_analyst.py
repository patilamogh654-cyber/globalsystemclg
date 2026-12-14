from collections.abc import Generator
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, joinedload, sessionmaker

from app.database import get_db
from app.main import app
from app.models import Client, Employee
from app.services.agent_tools import compare_months, get_invoices, get_usage_by_month
from app.services.billing_analyst import (
    MAX_LOOPS,
    TOOL_REGISTRY,
    run_billing_analyst,
)
from scripts.reseed import DEMO_PASSWORD, reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def analyst_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    db_path = tmp_path / "test_billing_analyst.db"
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


class _SequenceMockLLM:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def invoke(self, _messages) -> SimpleNamespace:
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return SimpleNamespace(content=self._responses[idx])


class _NonTerminatingMockLLM:
    def __init__(self, client_id: int) -> None:
        self.client_id = client_id
        self.reflect_calls = 0

    def invoke(self, messages) -> SimpleNamespace:
        system_text = str(messages[0].content)
        if "planner" in system_text:
            return SimpleNamespace(
                content=json.dumps(
                    {
                        "tool_calls": [
                            {"tool": "get_invoices", "args": {"client_id": self.client_id}}
                        ]
                    }
                )
            )
        if "enough_data" in system_text:
            self.reflect_calls += 1
            return SimpleNamespace(
                content=json.dumps(
                    {
                        "enough_data": False,
                        "next_tool_calls": [
                            {"tool": "get_invoices", "args": {"client_id": self.client_id}}
                        ],
                    }
                )
            )
        return SimpleNamespace(content="Stopped after loop cap.")


def test_billing_analyst_tool_sequence_for_invoice_increase_question(
    analyst_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = analyst_env
    with session_factory() as session:
        prudent = session.scalar(
            select(Client).where(Client.name == "Prudent Clothing")
        )
        assert prudent is not None
        client_id = prudent.id

    mock_llm = _SequenceMockLLM(
        [
            json.dumps(
                {
                    "tool_calls": [
                        {
                            "tool": "get_invoices",
                            "args": {"client_id": client_id, "role": "Admin"},
                        },
                        {
                            "tool": "compare_months",
                            "args": {
                                "client_id": client_id,
                                "month_a": "2026-09",
                                "month_b": "2026-10",
                            },
                        },
                    ]
                }
            ),
            json.dumps({"enough_data": True}),
            "Usage rose from 4,500 to 6,050 orders during the festive month.",
        ]
    )

    login_resp = client.post(
        "/auth/login",
        json={
            "email": "neha.deshmukh@globalsystem.local",
            "password": DEMO_PASSWORD,
        },
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    with patch(
        "app.services.billing_analyst.build_default_llm", return_value=mock_llm
    ):
        resp = client.post(
            "/agents/billing-analyst/ask",
            json={"question": "Why did Prudent's March invoice go up?"},
            headers=headers,
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["tools_called"] == ["get_invoices", "compare_months"]
    assert body["loops"] == 1
    assert "6,050" in body["answer"]


def test_billing_analyst_enforces_loop_cap_of_5(
    analyst_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    _, session_factory = analyst_env
    with session_factory() as session:
        prudent = session.scalar(
            select(Client).where(Client.name == "Prudent Clothing")
        )
        finance_emp = next(
            emp
            for emp in session.scalars(
                select(Employee).options(joinedload(Employee.role))
            ).all()
            if emp.role.name == "Finance"
        )
        assert prudent is not None

        mock_llm = _NonTerminatingMockLLM(client_id=prudent.id)
        result = run_billing_analyst(
            session,
            "Keep checking invoices",
            employee_id=finance_emp.id,
            role="Finance",
            llm=mock_llm,
        )

    assert result["loops"] == MAX_LOOPS == 5
    assert len(result["tools_called"]) == 5


def test_billing_analyst_tool_registry_is_strictly_read_only() -> None:
    assert set(TOOL_REGISTRY.keys()) == {
        "get_usage_by_month",
        "get_invoices",
        "compare_months",
    }
    assert list(TOOL_REGISTRY.values()) == [
        get_usage_by_month,
        get_invoices,
        compare_months,
    ]
    forbidden_prefixes = ("create", "update", "delete", "generate", "patch", "post")
    for name in TOOL_REGISTRY:
        assert not name.startswith(forbidden_prefixes)
