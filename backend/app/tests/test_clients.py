from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.main import app
from app.models import Client, ClientSystem, Employee, Role
from app.services.auth_service import hash_password

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def client_test_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    db_path = tmp_path / "test_clients.db"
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
                    name="Admin User",
                    email="admin@example.com",
                    password_hash=hash_password("pass1234"),
                    role_id=roles["Admin"],
                    is_active=True,
                ),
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
                Employee(
                    name="Finance User",
                    email="finance@example.com",
                    password_hash=hash_password("pass1234"),
                    role_id=roles["Finance"],
                    is_active=True,
                ),
            ]
        )
        session.commit()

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


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": "pass1234"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_orphaned_client_systems_rejected_at_db_level(
    client_test_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    _, session_factory = client_test_env
    with session_factory() as session:
        orphan = ClientSystem(
            client_id=99999,
            name="Orphan System",
            type="Web",
            status="active",
        )
        session.add(orphan)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        parent = Client(
            name="Acme Corp",
            contact_name="Jane Doe",
            contact_email="jane@acme.test",
            status="active",
        )
        session.add(parent)
        session.flush()
        session.add(
            ClientSystem(
                client_id=parent.id,
                name="Acme Portal",
                type="Web",
                status="active",
            )
        )
        session.commit()

        session.delete(parent)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_developer_gets_403_on_post_clients(
    client_test_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = client_test_env
    dev_headers = _auth_headers(client, "dev@example.com")

    resp = client.post(
        "/clients",
        json={
            "name": "Blocked Client",
            "contact_name": "Test",
            "contact_email": "test@example.com",
        },
        headers=dev_headers,
    )
    assert resp.status_code == 403


def test_get_clients_works_for_all_four_roles(
    client_test_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = client_test_env
    pm_headers = _auth_headers(client, "pm@example.com")

    create_resp = client.post(
        "/clients",
        json={
            "name": "Test Client",
            "contact_name": "Sam",
            "contact_email": "sam@testclient.local",
        },
        headers=pm_headers,
    )
    assert create_resp.status_code == 201

    for email in (
        "admin@example.com",
        "pm@example.com",
        "dev@example.com",
        "finance@example.com",
    ):
        headers = _auth_headers(client, email)
        resp = client.get("/clients", headers=headers)
        assert resp.status_code == 200
        assert len(resp.json()) == 1


def test_invalid_client_id_on_client_system_create_is_rejected(
    client_test_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = client_test_env
    admin_headers = _auth_headers(client, "admin@example.com")

    resp = client.post(
        "/client-systems",
        json={
            "client_id": 99999,
            "name": "Invalid System",
            "type": "API",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 400
