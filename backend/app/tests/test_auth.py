from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.dependencies.auth import require_role
from app.main import app
from app.models import Employee, Role
from app.schemas.auth import CurrentEmployee
from app.config import settings
from app.services.auth_service import hash_password, reset_login_rate_limiter

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def client_with_db(tmp_path: Path) -> Generator[TestClient, None, None]:
    reset_login_rate_limiter()
    db_path = tmp_path / "test_auth.db"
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
        dev_role_id = session.scalar(select(Role.id).where(Role.name == "Developer"))
        assert dev_role_id is not None
        session.add(
            Employee(
                name="Dev User",
                email="dev@example.com",
                password_hash=hash_password("correct-password"),
                role_id=dev_role_id,
                is_active=True,
            )
        )
        session.add(
            Employee(
                name="Inactive User",
                email="inactive@example.com",
                password_hash=hash_password("correct-password"),
                role_id=dev_role_id,
                is_active=False,
            )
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
            yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_valid_login_returns_token_and_me_succeeds(client_with_db: TestClient) -> None:
    login_resp = client_with_db.post(
        "/auth/login",
        json={"email": "dev@example.com", "password": "correct-password"},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 0

    me_resp = client_with_db.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_resp.status_code == 200
    me_body = me_resp.json()
    assert me_body["email"] == "dev@example.com"
    assert me_body["role"] == "Developer"
    assert isinstance(me_body["id"], int)


def test_wrong_password_returns_401(client_with_db: TestClient) -> None:
    resp = client_with_db.post(
        "/auth/login",
        json={"email": "dev@example.com", "password": "wrong-password"},
    )
    assert resp.status_code == 401


def test_oversized_wrong_password_returns_401(client_with_db: TestClient) -> None:
    resp = client_with_db.post(
        "/auth/login",
        json={"email": "dev@example.com", "password": "x" * 100},
    )
    assert resp.status_code == 401


def test_deactivated_employee_cannot_log_in(client_with_db: TestClient) -> None:
    resp = client_with_db.post(
        "/auth/login",
        json={"email": "inactive@example.com", "password": "correct-password"},
    )
    assert resp.status_code == 401


def test_me_without_token_returns_401(client_with_db: TestClient) -> None:
    resp = client_with_db.get("/auth/me")
    assert resp.status_code == 401


def test_me_with_tampered_token_returns_401(client_with_db: TestClient) -> None:
    login_resp = client_with_db.post(
        "/auth/login",
        json={"email": "dev@example.com", "password": "correct-password"},
    )
    token = login_resp.json()["access_token"]
    tampered_token = f"{token[:-4]}xxxx"

    resp = client_with_db.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {tampered_token}"},
    )
    assert resp.status_code == 401


def test_me_with_expired_token_returns_401(client_with_db: TestClient) -> None:
    expired_token = jwt.encode(
        {
            "sub": "1",
            "role": "Developer",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.JWT_SECRET,
        algorithm="HS256",
    )

    resp = client_with_db.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert resp.status_code == 401


def test_require_role_returns_403_when_role_not_allowed(client_with_db: TestClient) -> None:
    @app.get("/_test/admin-only")
    def admin_only_route(
        current: CurrentEmployee = Depends(require_role("Admin")),
    ) -> CurrentEmployee:
        return current

    test_route = next(
        route for route in app.router.routes
        if getattr(route, "path", None) == "/_test/admin-only"
    )
    try:
        login_resp = client_with_db.post(
            "/auth/login",
            json={"email": "dev@example.com", "password": "correct-password"},
        )
        token = login_resp.json()["access_token"]

        resp = client_with_db.get(
            "/_test/admin-only",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403
    finally:
        app.router.routes.remove(test_route)
        app.openapi_schema = None


def test_login_rate_limiting_locks_out_after_5_failures(
    client_with_db: TestClient,
) -> None:
    for _ in range(5):
        resp = client_with_db.post(
            "/auth/login",
            json={"email": "dev@example.com", "password": "wrong-password"},
        )
        assert resp.status_code == 401

    locked_resp = client_with_db.post(
        "/auth/login",
        json={"email": "dev@example.com", "password": "correct-password"},
    )
    assert locked_resp.status_code == 429
