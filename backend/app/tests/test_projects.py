from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.main import app
from app.models import Client, ClientSystem, Employee, Project, Role
from app.schemas.project import ProjectStageUpdate
from app.services.auth_service import hash_password

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def project_test_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session], int], None, None]:
    db_path = tmp_path / "test_projects.db"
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
        roles = {r.name: r.id for r in session.scalars(select(Role)).all()}
        session.add_all(
            [
                Employee(
                    name="PM User",
                    email="pm@example.com",
                    password_hash=hash_password("pass1234"),
                    role_id=roles["PM"],
                    is_active=True,
                ),
                Employee(
                    name="Dev User",
                    email="dev@example.com",
                    password_hash=hash_password("pass1234"),
                    role_id=roles["Developer"],
                    is_active=True,
                ),
            ]
        )
        client = Client(
            name="Prudent Clothing",
            contact_name="Ritu",
            contact_email="ritu@prudent.local",
            status="active",
        )
        session.add(client)
        session.flush()

        system = ClientSystem(
            client_id=client.id,
            name="Prudent Clothing Management System",
            type="ERP",
            status="active",
        )
        session.add(system)
        session.flush()

        project = Project(
            client_system_id=system.id,
            name="Phase 1 Rollout",
            stage="requirements",
        )
        session.add(project)
        session.commit()
        project_id = project.id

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


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": "pass1234"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_requirements_to_planning_succeeds(
    project_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _, project_id = project_test_env
    pm_headers = _auth_headers(client, "pm@example.com")

    resp = client.patch(
        f"/projects/{project_id}/stage",
        json={"stage": "planning"},
        headers=pm_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["stage"] == "planning"


def test_requirements_to_testing_skip_returns_400(
    project_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _, project_id = project_test_env
    pm_headers = _auth_headers(client, "pm@example.com")

    resp = client.patch(
        f"/projects/{project_id}/stage",
        json={"stage": "testing"},
        headers=pm_headers,
    )
    assert resp.status_code == 400
    assert "planning" in resp.json()["detail"]


def test_developer_attempting_stage_change_gets_403(
    project_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _, project_id = project_test_env
    dev_headers = _auth_headers(client, "dev@example.com")

    resp = client.patch(
        f"/projects/{project_id}/stage",
        json={"stage": "planning"},
        headers=dev_headers,
    )
    assert resp.status_code == 403


def test_invalid_stage_string_rejected_at_schema_and_db_layers(
    project_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, session_factory, project_id = project_test_env
    pm_headers = _auth_headers(client, "pm@example.com")

    with pytest.raises(ValidationError):
        ProjectStageUpdate(stage="invalid_stage")

    api_resp = client.patch(
        f"/projects/{project_id}/stage",
        json={"stage": "invalid_stage"},
        headers=pm_headers,
    )
    assert api_resp.status_code == 422

    with session_factory() as session:
        system_id = session.scalar(select(ClientSystem.id))
        with pytest.raises(IntegrityError):
            session.execute(
                text(
                    "INSERT INTO projects (client_system_id, name, stage) "
                    "VALUES (:system_id, 'Bad Stage', 'invalid_stage')"
                ),
                {"system_id": system_id},
            )
            session.commit()
        session.rollback()
