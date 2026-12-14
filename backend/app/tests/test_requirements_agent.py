from collections.abc import Generator
import json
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
from app.models import AgentApproval, Project, Requirement
from scripts.reseed import DEMO_PASSWORD, reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def req_agent_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session], int], None, None]:
    db_path = tmp_path / "test_requirements_agent.db"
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
        project_id = session.scalar(select(Project.id))
        assert project_id is not None

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, TestingSessionLocal, project_id
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


class _ScriptedRequirementsLLM:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def invoke(self, _messages) -> SimpleNamespace:
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return SimpleNamespace(content=self._responses[idx])


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/auth/login",
        json={"email": email, "password": DEMO_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_propose_creates_pending_approval_and_pm_approves_via_normal_service(
    req_agent_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, session_factory, project_id = req_agent_env
    dev_headers = _auth_headers(client, "ananya.sharma@globalsystem.local")
    pm_headers = _auth_headers(client, "priya.nair@globalsystem.local")

    mock_llm = _ScriptedRequirementsLLM(
        [
            json.dumps(
                {
                    "title": "Barcode label printing",
                    "description": "Print garment SKU barcode labels on thermal printers.",
                }
            ),
            json.dumps({"needs_revision": False, "critique_notes": "Clear"}),
        ]
    )

    with patch(
        "app.services.requirements_agent.build_default_llm", return_value=mock_llm
    ):
        propose_resp = client.post(
            "/agents/requirements/propose",
            json={
                "project_id": project_id,
                "prompt": "Add barcode label printing for warehouse staff",
            },
            headers=dev_headers,
        )

    assert propose_resp.status_code == 201
    approval = propose_resp.json()
    assert approval["status"] == "pending"
    assert approval["decided_by"] is None
    assert approval["proposed_data"]["title"] == "Barcode label printing"
    assert approval["proposed_data"]["duplicate_flag"] is False

    with session_factory() as session:
        assert session.scalar(select(func.count(Requirement.id))) == 8
        assert session.scalar(select(func.count(AgentApproval.id))) == 1

    # Developer cannot decide approvals
    dev_decide = client.post(
        f"/agents/requirements/approvals/{approval['id']}/decide",
        json={"decision": "approved"},
        headers=dev_headers,
    )
    assert dev_decide.status_code == 403

    # PM approves -> creates Requirement via normal service and records audit fields
    pm_decide = client.post(
        f"/agents/requirements/approvals/{approval['id']}/decide",
        json={"decision": "approved"},
        headers=pm_headers,
    )
    assert pm_decide.status_code == 200
    decided = pm_decide.json()
    assert decided["status"] == "approved"
    assert decided["decided_by"] is not None
    assert decided["decided_at"] is not None
    assert decided["created_requirement_id"] is not None

    with session_factory() as session:
        assert session.scalar(select(func.count(Requirement.id))) == 9
        created_req = session.get(Requirement, decided["created_requirement_id"])
        assert created_req is not None
        assert created_req.title == "Barcode label printing"
        assert created_req.status == "draft"
        assert created_req.created_by == decided["decided_by"]


def test_duplicate_title_input_is_flagged_in_draft_and_revise_capped_at_2(
    req_agent_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _, project_id = req_agent_env
    dev_headers = _auth_headers(client, "ananya.sharma@globalsystem.local")

    # Force critique to keep asking for revisions; cap of 2 must stop the loop
    mock_llm = _ScriptedRequirementsLLM(
        [
            json.dumps(
                {
                    "title": "POS billing",
                    "description": "POS checkout for store counters.",
                }
            ),
            json.dumps({"needs_revision": True, "critique_notes": "Add details"}),
            json.dumps(
                {
                    "title": "POS billing",
                    "description": "POS checkout with barcode scanner.",
                }
            ),
            json.dumps({"needs_revision": True, "critique_notes": "Clarify split pay"}),
            json.dumps(
                {
                    "title": "POS billing",
                    "description": "POS checkout with split payment support.",
                }
            ),
        ]
    )

    with patch(
        "app.services.requirements_agent.build_default_llm", return_value=mock_llm
    ):
        resp = client.post(
            "/agents/requirements/propose",
            json={"project_id": project_id, "prompt": "We need POS billing"},
            headers=dev_headers,
        )

    assert resp.status_code == 201
    data = resp.json()["proposed_data"]
    assert data["duplicate_flag"] is True
    assert "POS billing" in data["similar_titles"]
    assert data["loops"] == 2
