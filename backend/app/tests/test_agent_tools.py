from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, joinedload, sessionmaker

from app.models import Client, Employee, Project
from app.services.agent_tools import (
    compare_months,
    get_invoices,
    get_requirements,
    get_usage_by_month,
)
from scripts.reseed import reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


@pytest.fixture()
def seeded_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "test_agent_tools.db"
    db_url = f"sqlite:///{db_path}"

    alembic_cfg = Config(str(ALEMBIC_INI))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url, future=True)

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
        yield session

    engine.dispose()


def _employee_by_role(session: Session, role_name: str) -> Employee:
    employees = list(
        session.scalars(select(Employee).options(joinedload(Employee.role))).all()
    )
    for emp in employees:
        if emp.role.name == role_name:
            return emp
    raise AssertionError(f"Missing seeded employee for role {role_name}")


def test_agent_tools_return_prudent_clothing_data(seeded_session: Session) -> None:
    finance_emp = _employee_by_role(seeded_session, "Finance")
    pm_emp = _employee_by_role(seeded_session, "PM")
    client = seeded_session.scalar(
        select(Client).where(Client.name == "Prudent Clothing")
    )
    project = seeded_session.scalar(select(Project))
    assert client is not None and project is not None

    oct_usage = get_usage_by_month(
        seeded_session,
        client.id,
        "2026-10",
        employee_id=finance_emp.id,
        role="Finance",
    )
    assert oct_usage["total_quantity"] == 6050
    assert len(oct_usage["records"]) == 4

    invoices = get_invoices(
        seeded_session,
        client.id,
        employee_id=finance_emp.id,
        role="Finance",
    )
    assert len(invoices) == 6
    assert {inv["status"] for inv in invoices} == {"draft", "sent", "paid", "overdue"}

    comparison = compare_months(
        seeded_session,
        client.id,
        "2026-09",
        "2026-10",
        employee_id=finance_emp.id,
        role="Finance",
    )
    assert comparison["total_a"] == 4500
    assert comparison["total_b"] == 6050
    assert comparison["difference"] == 1550

    reqs = get_requirements(
        seeded_session,
        project.id,
        employee_id=pm_emp.id,
        role="PM",
    )
    assert len(reqs) == 8


def test_agent_tools_raise_permission_error_for_disallowed_roles(
    seeded_session: Session,
) -> None:
    dev_emp = _employee_by_role(seeded_session, "Developer")
    finance_emp = _employee_by_role(seeded_session, "Finance")
    client = seeded_session.scalar(
        select(Client).where(Client.name == "Prudent Clothing")
    )
    project = seeded_session.scalar(select(Project))
    assert client is not None and project is not None

    with pytest.raises(PermissionError):
        get_usage_by_month(
            seeded_session,
            client.id,
            "2026-10",
            employee_id=dev_emp.id,
            role="Developer",
        )

    with pytest.raises(PermissionError):
        get_invoices(
            seeded_session,
            client.id,
            employee_id=dev_emp.id,
            role="Developer",
        )

    with pytest.raises(PermissionError):
        compare_months(
            seeded_session,
            client.id,
            "2026-09",
            "2026-10",
            employee_id=dev_emp.id,
            role="Developer",
        )

    # Spoofed role argument must also be rejected
    with pytest.raises(PermissionError):
        get_invoices(
            seeded_session,
            client.id,
            employee_id=dev_emp.id,
            role="Admin",
        )

    with pytest.raises(PermissionError):
        get_requirements(
            seeded_session,
            project.id,
            employee_id=finance_emp.id,
            role="Finance",
        )
