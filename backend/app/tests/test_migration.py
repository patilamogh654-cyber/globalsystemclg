from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Employee, Role

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


def _create_sqlite_engine(db_path: Path):
    engine = create_engine(f"sqlite:///{db_path}", future=True)

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def test_migration_runs_clean_and_enforces_role_fk(tmp_path: Path) -> None:
    db_path = tmp_path / "test_migration.db"
    db_url = f"sqlite:///{db_path}"

    alembic_cfg = Config(str(ALEMBIC_INI))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")

    engine = _create_sqlite_engine(db_path)
    try:
        with Session(engine) as session:
            role_names = set(session.scalars(select(Role.name)).all())
            assert role_names == {"Admin", "PM", "Developer", "Finance"}

            admin_role_id = session.scalar(select(Role.id).where(Role.name == "Admin"))
            assert admin_role_id is not None

            valid_employee = Employee(
                name="Alice",
                email="alice@example.com",
                password_hash="hashed-password",
                role_id=admin_role_id,
            )
            session.add(valid_employee)
            session.commit()

            invalid_employee = Employee(
                name="Bob",
                email="bob@example.com",
                password_hash="hashed-password",
                role_id=9999,
            )
            session.add(invalid_employee)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        engine.dispose()
