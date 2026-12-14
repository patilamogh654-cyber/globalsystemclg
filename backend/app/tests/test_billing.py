from collections import defaultdict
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
from app.models import Employee, Role, Subscription, UsageRecord
from app.services.auth_service import hash_password
from scripts.reseed import reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def billing_test_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session], int], None, None]:
    db_path = tmp_path / "test_billing.db"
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
        roles = {r.name: r.id for r in session.scalars(select(Role)).all()}
        session.add(
            Employee(
                name="Test Finance",
                email="testfin@example.com",
                password_hash=hash_password("pass1234"),
                role_id=roles["Finance"],
                is_active=True,
            )
        )
        session.commit()
        subscription_id = session.scalar(select(Subscription.id))
        assert subscription_id is not None

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, TestingSessionLocal, subscription_id
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _auth_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_pm_gets_403_creating_usage_record(
    billing_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _, subscription_id = billing_test_env
    pm_headers = _auth_headers(client, "priya.nair@globalsystem.local", "Demo@1234")

    resp = client.post(
        "/usage-records",
        json={
            "subscription_id": subscription_id,
            "quantity": 500,
            "recorded_date": "2026-12-29",
        },
        headers=pm_headers,
    )
    assert resp.status_code == 403


def test_reseeded_monthly_usage_totals_match_expected_range_and_festive_bump(
    billing_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    _, session_factory, subscription_id = billing_test_env
    with session_factory() as session:
        records = list(
            session.scalars(
                select(UsageRecord).where(UsageRecord.subscription_id == subscription_id)
            ).all()
        )
        assert len(records) == 24

        monthly_totals: dict[tuple[int, int], int] = defaultdict(int)
        for rec in records:
            monthly_totals[(rec.recorded_date.year, rec.recorded_date.month)] += rec.quantity

        assert len(monthly_totals) == 6
        for total in monthly_totals.values():
            assert 3800 <= total <= 6500

        festive_min = min(monthly_totals[(2026, 10)], monthly_totals[(2026, 11)])
        normal_max = max(
            total
            for ym, total in monthly_totals.items()
            if ym not in {(2026, 10), (2026, 11)}
        )
        assert festive_min > normal_max


def test_invalid_subscription_id_is_rejected(
    billing_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _, _ = billing_test_env
    fin_headers = _auth_headers(client, "testfin@example.com", "pass1234")

    resp = client.post(
        "/usage-records",
        json={
            "subscription_id": 99999,
            "quantity": 500,
            "recorded_date": "2026-12-29",
        },
        headers=fin_headers,
    )
    assert resp.status_code == 400
