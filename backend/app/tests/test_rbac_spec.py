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
from app.models import Client, ClientSystem, Employee, Role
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
def spec_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    db_path = tmp_path / "test_rbac_spec.db"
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


def _headers_for(client: TestClient, role: str) -> dict[str, str]:
    resp = client.post(
        "/auth/login",
        json={"email": ROLE_EMAILS[role], "password": DEMO_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_employee_crud_only_admin_and_password_hashed(
    spec_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = spec_env
    with session_factory() as session:
        dev_role_id = session.scalar(select(Role.id).where(Role.name == "Developer"))
        target_emp_id = session.scalar(
            select(Employee.id).where(Employee.email == "vikram.iyer@globalsystem.local")
        )
        assert dev_role_id is not None and target_emp_id is not None

    # Non-Admin roles get 403 on create, update, deactivate
    for role in ("PM", "Developer", "Finance"):
        headers = _headers_for(client, role)
        assert (
            client.post(
                "/employees",
                json={
                    "name": f"Blocked {role}",
                    "email": f"blocked.{role.lower()}@globalsystem.local",
                    "password": "PlainPassword123",
                    "role_id": dev_role_id,
                },
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/employees/{target_emp_id}",
                json={"name": "Nope"},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/employees/{target_emp_id}",
                json={"is_active": False},
                headers=headers,
            ).status_code
            == 403
        )

    # Admin succeeds and password is hashed, never stored/returned in plaintext
    admin_headers = _headers_for(client, "Admin")
    raw_password = "SuperSecretPassword!99"
    create_resp = client.post(
        "/employees",
        json={
            "name": "Created By Admin",
            "email": "created.admin@globalsystem.local",
            "password": raw_password,
            "role_id": dev_role_id,
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    assert "password_hash" not in create_resp.json()
    assert raw_password not in create_resp.text
    created_id = create_resp.json()["id"]

    with session_factory() as session:
        db_emp = session.get(Employee, created_id)
        assert db_emp is not None
        assert db_emp.password_hash != raw_password
        assert db_emp.password_hash.startswith("$2")

    patch_resp = client.patch(
        f"/employees/{created_id}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["is_active"] is False
    assert "password_hash" not in patch_resp.json()


def test_client_and_system_rbac_all_four_roles_and_invalid_client_id(
    spec_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = spec_env
    with session_factory() as session:
        existing_client_id = session.scalar(select(Client.id))
        existing_system_id = session.scalar(select(ClientSystem.id))
        assert existing_client_id is not None and existing_system_id is not None

    # All 4 roles can GET /clients and GET /client-systems
    for role in ("Admin", "PM", "Developer", "Finance"):
        headers = _headers_for(client, role)
        assert client.get("/clients", headers=headers).status_code == 200
        assert client.get("/client-systems", headers=headers).status_code == 200

    # Admin and PM can POST & PATCH Client and ClientSystem
    for role in ("Admin", "PM"):
        headers = _headers_for(client, role)
        c_resp = client.post(
            "/clients",
            json={
                "name": f"Client {role}",
                "contact_name": "Contact",
                "contact_email": f"{role.lower()}@client.local",
            },
            headers=headers,
        )
        assert c_resp.status_code == 201
        cid = c_resp.json()["id"]
        assert (
            client.patch(
                f"/clients/{cid}",
                json={"status": "inactive"},
                headers=headers,
            ).status_code
            == 200
        )

        s_resp = client.post(
            "/client-systems",
            json={"client_id": cid, "name": f"Sys {role}", "type": "Web"},
            headers=headers,
        )
        assert s_resp.status_code == 201
        sid = s_resp.json()["id"]
        assert (
            client.patch(
                f"/client-systems/{sid}",
                json={"status": "inactive"},
                headers=headers,
            ).status_code
            == 200
        )

        # Invalid client_id rejected with 400
        bad_sys = client.post(
            "/client-systems",
            json={"client_id": 999999, "name": "Bad", "type": "ERP"},
            headers=headers,
        )
        assert bad_sys.status_code == 400
        assert "client_id" in bad_sys.json()["detail"]

    # Developer and Finance get 403 on POST/PATCH Client and ClientSystem
    for role in ("Developer", "Finance"):
        headers = _headers_for(client, role)
        assert (
            client.post(
                "/clients",
                json={
                    "name": "Denied",
                    "contact_name": "X",
                    "contact_email": "x@x.local",
                },
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/clients/{existing_client_id}",
                json={"name": "Denied"},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/client-systems",
                json={"client_id": existing_client_id, "name": "Denied", "type": "ERP"},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/client-systems/{existing_system_id}",
                json={"name": "Denied"},
                headers=headers,
            ).status_code
            == 403
        )
