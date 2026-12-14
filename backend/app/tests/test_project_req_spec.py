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
from app.models import ClientSystem
from scripts.reseed import DEMO_PASSWORD, reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"

ROLE_EMAILS = {
    "Admin": "aarav.mehta@globalsystem.local",
    "PM": "priya.nair@globalsystem.local",
    "Developer": "ananya.sharma@globalsystem.local",
    "Finance": "neha.deshmukh@globalsystem.local",
}


@pytest.fixture()
def project_req_spec_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, int], None, None]:
    db_path = tmp_path / "test_project_req_spec.db"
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
        system_id = session.scalar(select(ClientSystem.id))
        assert system_id is not None

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, system_id
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _headers(client: TestClient, role: str) -> dict[str, str]:
    resp = client.post(
        "/auth/login",
        json={"email": ROLE_EMAILS[role], "password": DEMO_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_project_stage_sequential_skip_backward_and_rbac(
    project_req_spec_env: tuple[TestClient, int],
) -> None:
    client, system_id = project_req_spec_env
    pm_headers = _headers(client, "PM")
    admin_headers = _headers(client, "Admin")
    dev_headers = _headers(client, "Developer")
    fin_headers = _headers(client, "Finance")

    create_resp = client.post(
        "/projects",
        json={"client_system_id": system_id, "name": "Spec Project"},
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    project_id = create_resp.json()["id"]
    assert create_resp.json()["stage"] == "requirements"

    # Skip requirements -> testing returns 400
    skip_resp = client.patch(
        f"/projects/{project_id}/stage",
        json={"stage": "testing"},
        headers=pm_headers,
    )
    assert skip_resp.status_code == 400

    # Developer & Finance get 403 attempting any stage change
    for headers in (dev_headers, fin_headers):
        assert (
            client.patch(
                f"/projects/{project_id}/stage",
                json={"stage": "planning"},
                headers=headers,
            ).status_code
            == 403
        )

    # Sequential forward transitions succeed: requirements -> planning -> development -> testing -> released
    assert (
        client.patch(
            f"/projects/{project_id}/stage",
            json={"stage": "planning"},
            headers=pm_headers,
        ).status_code
        == 200
    )
    # Backward transition planning -> requirements returns 400
    assert (
        client.patch(
            f"/projects/{project_id}/stage",
            json={"stage": "requirements"},
            headers=pm_headers,
        ).status_code
        == 400
    )

    for next_stage in ("development", "testing", "released"):
        resp = client.patch(
            f"/projects/{project_id}/stage",
            json={"stage": next_stage},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["stage"] == next_stage

    # Backward from released -> testing returns 400
    assert (
        client.patch(
            f"/projects/{project_id}/stage",
            json={"stage": "testing"},
            headers=admin_headers,
        ).status_code
        == 400
    )


def test_requirements_default_draft_rbac_and_nonexistent_project(
    project_req_spec_env: tuple[TestClient, int],
) -> None:
    client, system_id = project_req_spec_env
    pm_headers = _headers(client, "PM")
    admin_headers = _headers(client, "Admin")
    dev_headers = _headers(client, "Developer")
    fin_headers = _headers(client, "Finance")

    proj_resp = client.post(
        "/projects",
        json={"client_system_id": system_id, "name": "Req Spec Project"},
        headers=admin_headers,
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    # Developer and PM creations default to draft (even if status is passed)
    dev_req = client.post(
        "/requirements",
        json={"project_id": project_id, "title": "Dev Req", "status": "approved"},
        headers=dev_headers,
    )
    assert dev_req.status_code == 201
    assert dev_req.json()["status"] == "draft"
    dev_req_id = dev_req.json()["id"]

    pm_req = client.post(
        "/requirements",
        json={"project_id": project_id, "title": "PM Req"},
        headers=pm_headers,
    )
    assert pm_req.status_code == 201
    assert pm_req.json()["status"] == "draft"
    pm_req_id = pm_req.json()["id"]

    # Developer and Finance get 403 attempting to approve/reject
    for headers in (dev_headers, fin_headers):
        assert (
            client.patch(
                f"/requirements/{dev_req_id}/status",
                json={"status": "approved"},
                headers=headers,
            ).status_code
            == 403
        )

    # PM approves and Admin rejects
    assert (
        client.patch(
            f"/requirements/{dev_req_id}/status",
            json={"status": "approved"},
            headers=pm_headers,
        ).json()["status"]
        == "approved"
    )
    assert (
        client.patch(
            f"/requirements/{pm_req_id}/status",
            json={"status": "rejected"},
            headers=admin_headers,
        ).json()["status"]
        == "rejected"
    )

    # Nonexistent project_id rejected (400)
    bad_req = client.post(
        "/requirements",
        json={"project_id": 999999, "title": "Orphan"},
        headers=dev_headers,
    )
    assert bad_req.status_code == 400
