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
from app.models import Employee, Role
from app.services.auth_service import hash_password

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def employee_test_env(tmp_path: Path) -> Generator[tuple[TestClient, dict[str, int]], None, None]:
    db_path = tmp_path / "test_employees.db"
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

    role_ids: dict[str, int] = {}
    with TestingSessionLocal() as session:
        for role in session.scalars(select(Role)).all():
            role_ids[role.name] = role.id

        session.add_all(
            [
                Employee(
                    name="Admin User",
                    email="admin@example.com",
                    password_hash=hash_password("admin-pass"),
                    role_id=role_ids["Admin"],
                    is_active=True,
                ),
                Employee(
                    name="PM User",
                    email="pm@example.com",
                    password_hash=hash_password("pm-pass"),
                    role_id=role_ids["PM"],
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
            yield client, role_ids
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_admin_can_create_list_update_and_deactivate_employee(
    employee_test_env: tuple[TestClient, dict[str, int]],
) -> None:
    client, role_ids = employee_test_env
    admin_headers = _login_headers(client, "admin@example.com", "admin-pass")

    create_resp = client.post(
        "/employees",
        json={
            "name": "New Dev",
            "email": "newdev@example.com",
            "password": "dev-password",
            "role_id": role_ids["Developer"],
        },
        headers=admin_headers,
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert "password_hash" not in created
    assert created["email"] == "newdev@example.com"
    assert created["is_active"] is True

    list_resp = client.get("/employees", headers=admin_headers)
    assert list_resp.status_code == 200
    employees = list_resp.json()
    assert len(employees) == 3
    assert all("password_hash" not in emp for emp in employees)

    deactivate_resp = client.patch(
        f"/employees/{created['id']}",
        json={"is_active": False, "name": "Deactivated Dev"},
        headers=admin_headers,
    )
    assert deactivate_resp.status_code == 200
    deactivated = deactivate_resp.json()
    assert "password_hash" not in deactivated
    assert deactivated["is_active"] is False
    assert deactivated["name"] == "Deactivated Dev"

    login_resp = client.post(
        "/auth/login",
        json={"email": "newdev@example.com", "password": "dev-password"},
    )
    assert login_resp.status_code == 401


def test_pm_gets_403_on_post_employees(
    employee_test_env: tuple[TestClient, dict[str, int]],
) -> None:
    client, role_ids = employee_test_env
    pm_headers = _login_headers(client, "pm@example.com", "pm-pass")

    resp = client.post(
        "/employees",
        json={
            "name": "Blocked User",
            "email": "blocked@example.com",
            "password": "password123",
            "role_id": role_ids["Developer"],
        },
        headers=pm_headers,
    )
    assert resp.status_code == 403
