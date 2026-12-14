from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.main import app
from scripts.reseed import DEMO_PASSWORD, DEMO_REQUIREMENTS, reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def dashboard_test_env(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "test_dashboard.db"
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
            yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/auth/login",
        json={"email": email, "password": DEMO_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_dashboard_summary_matches_reseed_counts_for_all_roles(
    dashboard_test_env: TestClient,
) -> None:
    expected_draft_reqs = sum(1 for r in DEMO_REQUIREMENTS if r["status"] == "draft")
    expected = {
        "active_clients": 1,
        "active_projects": 1,
        "draft_requirements_count": expected_draft_reqs,
        "unpaid_invoices_count": 2,  # 1 sent + 1 overdue
    }

    assert dashboard_test_env.get("/dashboard/summary").status_code == 401

    for email in (
        "aarav.mehta@globalsystem.local",
        "priya.nair@globalsystem.local",
        "ananya.sharma@globalsystem.local",
        "neha.deshmukh@globalsystem.local",
    ):
        resp = dashboard_test_env.get(
            "/dashboard/summary",
            headers=_auth_headers(dashboard_test_env, email),
        )
        assert resp.status_code == 200
        assert resp.json() == expected
