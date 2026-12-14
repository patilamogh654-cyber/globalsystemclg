from collections import Counter
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, joinedload

from app.models import Client, ClientSystem, Employee, Project, Requirement
from app.services.auth_service import verify_password
from scripts.reseed import DEMO_PASSWORD, reseed

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


def test_reseed_creates_six_employees_with_role_distribution(tmp_path: Path) -> None:
    db_path = tmp_path / "test_reseed.db"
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

    try:
        with Session(engine) as session:
            reseed(session)
            reseed(session)

            employees = list(
                session.scalars(
                    select(Employee).options(joinedload(Employee.role))
                ).all()
            )
            assert len(employees) == 6

            role_counts = Counter(emp.role.name for emp in employees)
            assert dict(role_counts) == {
                "Admin": 1,
                "PM": 2,
                "Developer": 2,
                "Finance": 1,
            }
            assert all(
                verify_password(DEMO_PASSWORD, emp.password_hash)
                for emp in employees
            )

            clients = list(session.scalars(select(Client)).all())
            assert len(clients) == 1
            assert clients[0].name == "Prudent Clothing"

            systems = list(session.scalars(select(ClientSystem)).all())
            assert len(systems) == 1
            assert systems[0].name == "Prudent Clothing Management System"
            assert systems[0].client_id == clients[0].id

            projects = list(session.scalars(select(Project)).all())
            assert len(projects) == 1
            assert projects[0].client_system_id == systems[0].id
            assert projects[0].stage == "development"

            requirements = list(
                session.scalars(
                    select(Requirement).where(Requirement.project_id == projects[0].id)
                ).all()
            )
            assert len(requirements) == 8
            status_counts = Counter(req.status for req in requirements)
            assert status_counts["draft"] >= 1
            assert status_counts["approved"] >= 1
            assert status_counts["rejected"] >= 1
    finally:
        engine.dispose()
