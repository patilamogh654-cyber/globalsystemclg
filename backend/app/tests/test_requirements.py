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
from app.models import Client, ClientSystem, Employee, Project, Role
from app.services.auth_service import hash_password

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def requirement_test_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, int], None, None]:
    db_path = tmp_path / "test_requirements.db"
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
            name="Phase 1",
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
            yield client, project_id
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": "pass1234"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_developer_create_defaults_to_draft_and_pm_approves(
    requirement_test_env: tuple[TestClient, int],
) -> None:
    client, project_id = requirement_test_env
    dev_headers = _auth_headers(client, "dev@example.com")
    pm_headers = _auth_headers(client, "pm@example.com")

    create_resp = client.post(
        "/requirements",
        json={
            "project_id": project_id,
            "title": "Inventory Export",
            "description": "Allow CSV export of stock levels",
        },
        headers=dev_headers,
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["status"] == "draft"
    assert created["project_id"] == project_id

    dev_approve_resp = client.patch(
        f"/requirements/{created['id']}/status",
        json={"status": "approved"},
        headers=dev_headers,
    )
    assert dev_approve_resp.status_code == 403

    pm_approve_resp = client.patch(
        f"/requirements/{created['id']}/status",
        json={"status": "approved"},
        headers=pm_headers,
    )
    assert pm_approve_resp.status_code == 200
    assert pm_approve_resp.json()["status"] == "approved"


def test_invalid_project_id_is_rejected(
    requirement_test_env: tuple[TestClient, int],
) -> None:
    client, _ = requirement_test_env
    dev_headers = _auth_headers(client, "dev@example.com")

    resp = client.post(
        "/requirements",
        json={
            "project_id": 99999,
            "title": "Orphan Requirement",
            "description": "Should fail",
        },
        headers=dev_headers,
    )
    assert resp.status_code == 400
