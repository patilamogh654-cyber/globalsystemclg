from collections.abc import Generator
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.main import app
from app.models import Client, Invoice, Subscription, UsageRecord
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
def billing_spec_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    db_path = tmp_path / "test_billing_spec.db"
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


def _headers(client: TestClient, role: str) -> dict[str, str]:
    resp = client.post(
        "/auth/login",
        json={"email": ROLE_EMAILS[role], "password": DEMO_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_subscription_and_usage_record_rbac_all_four_roles(
    billing_spec_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = billing_spec_env
    with session_factory() as session:
        client_id = session.scalar(select(Client.id))
        sub_id = session.scalar(select(Subscription.id))
        rec_id = session.scalar(select(UsageRecord.id))
        assert client_id is not None and sub_id is not None and rec_id is not None

    # All 4 roles get 200 on GET
    for role in ("Admin", "PM", "Developer", "Finance"):
        headers = _headers(client, role)
        assert client.get("/subscriptions", headers=headers).status_code == 200
        assert client.get("/usage-records", headers=headers).status_code == 200

    # PM and Developer get 403 on POST/PATCH Subscription and UsageRecord
    for role in ("PM", "Developer"):
        headers = _headers(client, role)
        assert (
            client.post(
                "/subscriptions",
                json={"client_id": client_id, "billing_unit": "orders", "rate": 5},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/subscriptions/{sub_id}",
                json={"rate": 5},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/usage-records",
                json={
                    "subscription_id": sub_id,
                    "quantity": 100,
                    "recorded_date": "2026-12-28",
                },
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/usage-records/{rec_id}",
                json={"quantity": 999},
                headers=headers,
            ).status_code
            == 403
        )

    # Finance and Admin succeed on POST/PATCH Subscription and UsageRecord
    for role in ("Finance", "Admin"):
        headers = _headers(client, role)
        s_resp = client.post(
            "/subscriptions",
            json={"client_id": client_id, "billing_unit": "api calls", "rate": 2},
            headers=headers,
        )
        assert s_resp.status_code == 201
        new_sub_id = s_resp.json()["id"]
        assert (
            client.patch(
                f"/subscriptions/{new_sub_id}",
                json={"rate": 3},
                headers=headers,
            ).status_code
            == 200
        )

        u_resp = client.post(
            "/usage-records",
            json={
                "subscription_id": new_sub_id,
                "quantity": 250,
                "recorded_date": "2026-12-28",
            },
            headers=headers,
        )
        assert u_resp.status_code == 201
        new_rec_id = u_resp.json()["id"]
        assert (
            client.patch(
                f"/usage-records/{new_rec_id}",
                json={"quantity": 300},
                headers=headers,
            ).status_code
            == 200
        )


def test_seeded_invoices_exact_math_statuses_and_invalid_subscription_rejected(
    billing_spec_env: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = billing_spec_env
    with session_factory() as session:
        invoices = list(
            session.scalars(select(Invoice).order_by(Invoice.period_start)).all()
        )
        assert len(invoices) == 6
        assert {inv.status for inv in invoices} == {"draft", "sent", "paid", "overdue"}

        for inv in invoices:
            sub = session.get(Subscription, inv.subscription_id)
            assert sub is not None
            records = list(
                session.scalars(
                    select(UsageRecord).where(
                        UsageRecord.subscription_id == inv.subscription_id,
                        UsageRecord.recorded_date >= inv.period_start,
                        UsageRecord.recorded_date <= inv.period_end,
                    )
                ).all()
            )
            expected_usage = sum(r.quantity for r in records)
            expected_amount = Decimal(expected_usage) * Decimal(str(sub.rate))
            assert inv.total_usage == expected_usage
            assert Decimal(str(inv.total_amount)) == expected_amount

    # Only Finance/Admin can generate invoices; invalid subscription_id -> 400
    for role in ("PM", "Developer"):
        assert (
            client.post(
                "/invoices/generate",
                json={
                    "subscription_id": 1,
                    "period_start": "2026-12-01",
                    "period_end": "2026-12-31",
                },
                headers=_headers(client, role),
            ).status_code
            == 403
        )

    fin_headers = _headers(client, "Finance")
    bad_resp = client.post(
        "/invoices/generate",
        json={
            "subscription_id": 999999,
            "period_start": "2026-12-01",
            "period_end": "2026-12-31",
        },
        headers=fin_headers,
    )
    assert bad_resp.status_code == 400
