from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.main import app
from app.models import Employee, Invoice, Role, Subscription
from app.services.auth_service import hash_password
from app.services.billing_service import calculate_invoice
from scripts.reseed import reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@dataclass
class _StubSubscription:
    rate: float


@dataclass
class _StubUsageRecord:
    quantity: int


def test_calculate_invoice_4200_orders_at_rate_4_equals_16800_exactly() -> None:
    sub = _StubSubscription(rate=4)
    records = [
        _StubUsageRecord(quantity=1000),
        _StubUsageRecord(quantity=1200),
        _StubUsageRecord(quantity=2000),
    ]
    total_usage, total_amount = calculate_invoice(sub, records)
    assert total_usage == 4200
    assert total_amount == 16800


@pytest.fixture()
def invoice_test_env(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session], int], None, None]:
    db_path = tmp_path / "test_invoices.db"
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
                email="fin@example.com",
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


def test_generate_invoice_is_finance_and_admin_only(
    invoice_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    client, _, subscription_id = invoice_test_env
    payload = {
        "subscription_id": subscription_id,
        "period_start": "2026-07-01",
        "period_end": "2026-07-31",
    }

    for email in (
        "priya.nair@globalsystem.local",
        "ananya.sharma@globalsystem.local",
    ):
        headers = _auth_headers(client, email, "Demo@1234")
        resp = client.post("/invoices/generate", json=payload, headers=headers)
        assert resp.status_code == 403

    fin_headers = _auth_headers(client, "fin@example.com", "pass1234")
    fin_resp = client.post("/invoices/generate", json=payload, headers=fin_headers)
    assert fin_resp.status_code == 201
    body = fin_resp.json()
    assert body["status"] == "draft"
    assert body["total_usage"] == 4060
    assert body["total_amount"] == 16240.0

    admin_headers = _auth_headers(client, "aarav.mehta@globalsystem.local", "Demo@1234")
    admin_resp = client.post("/invoices/generate", json=payload, headers=admin_headers)
    assert admin_resp.status_code == 201
    assert admin_resp.json()["status"] == "draft"


def test_every_invoice_status_appears_after_reseed(
    invoice_test_env: tuple[TestClient, sessionmaker[Session], int],
) -> None:
    _, session_factory, _ = invoice_test_env
    with session_factory() as session:
        invoices = list(session.scalars(select(Invoice)).all())
        assert len(invoices) == 6
        statuses = {inv.status for inv in invoices}
        assert statuses == {"draft", "sent", "paid", "overdue"}
