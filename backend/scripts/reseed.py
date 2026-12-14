"""Standalone demo-data reseed script.

Drops and recreates all demo data (not schema), inserting 6 employees
(1 Admin, 2 PM, 2 Developer, 1 Finance) with the documented demo password
"Demo@1234". This is the only place demo passwords are created.
"""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Employee, Role
from app.services.auth_service import hash_password

DEMO_PASSWORD = "Demo@1234"
REQUIRED_ROLES = ("Admin", "PM", "Developer", "Finance")

DEMO_EMPLOYEES = [
    {"name": "Aarav Mehta", "email": "aarav.mehta@globalsystem.local", "role": "Admin"},
    {"name": "Priya Nair", "email": "priya.nair@globalsystem.local", "role": "PM"},
    {"name": "Rohan Kulkarni", "email": "rohan.kulkarni@globalsystem.local", "role": "PM"},
    {"name": "Ananya Sharma", "email": "ananya.sharma@globalsystem.local", "role": "Developer"},
    {"name": "Vikram Iyer", "email": "vikram.iyer@globalsystem.local", "role": "Developer"},
    {"name": "Neha Deshmukh", "email": "neha.deshmukh@globalsystem.local", "role": "Finance"},
]


def reseed(db: Session | None = None) -> None:
    """Delete existing demo rows and insert fresh roles and 6 demo employees."""
    owns_session = db is None
    session = SessionLocal() if db is None else db
    try:
        session.execute(delete(Employee))
        session.flush()

        existing_roles = {
            role.name: role for role in session.scalars(select(Role)).all()
        }
        for role_name in REQUIRED_ROLES:
            if role_name not in existing_roles:
                role = Role(name=role_name)
                session.add(role)
                session.flush()
                existing_roles[role_name] = role

        hashed = hash_password(DEMO_PASSWORD)
        for emp in DEMO_EMPLOYEES:
            session.add(
                Employee(
                    name=emp["name"],
                    email=emp["email"],
                    password_hash=hashed,
                    role_id=existing_roles[emp["role"]].id,
                    is_active=True,
                )
            )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


if __name__ == "__main__":
    reseed()
    print("Reseeded 6 demo employees.")
