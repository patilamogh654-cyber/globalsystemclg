"""Standalone demo-data reseed script.

Drops and recreates all demo data (not schema), inserting 6 employees
(1 Admin, 2 PM, 2 Developer, 1 Finance) with the documented demo password
"Demo@1234", the demo client "Prudent Clothing" and its system
"Prudent Clothing Management System", 1 Project in "development" stage with
8 mixed-status requirements, and 1 Subscription with 6 months of weekly
UsageRecord entries. This is the only place demo passwords are created.
"""

from calendar import monthrange
from datetime import date
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    Client,
    ClientSystem,
    Employee,
    Invoice,
    Project,
    Requirement,
    Role,
    Subscription,
    UsageRecord,
)
from app.services.auth_service import hash_password
from app.services.billing_service import calculate_invoice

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

DEMO_REQUIREMENTS = [
    {
        "title": "Inventory by size/color",
        "description": "Track SKU stock quantities broken down by garment size and color variant.",
        "status": "approved",
    },
    {
        "title": "Supplier purchase orders",
        "description": "Create, approve, and receive purchase orders from garment suppliers.",
        "status": "approved",
    },
    {
        "title": "POS billing",
        "description": "Fast barcode-based point-of-sale checkout with split payment support.",
        "status": "approved",
    },
    {
        "title": "Customer returns",
        "description": "Process exchanges and store-credit returns against original receipts.",
        "status": "draft",
    },
    {
        "title": "Daily sales report",
        "description": "End-of-day summary of store sales, discounts, and payment modes.",
        "status": "approved",
    },
    {
        "title": "Low-stock alert",
        "description": "Notify store managers when variant stock drops below reorder threshold.",
        "status": "draft",
    },
    {
        "title": "Customer loyalty",
        "description": "Points accrual and tier rewards program for repeat shoppers.",
        "status": "rejected",
    },
    {
        "title": "GST invoice",
        "description": "Generate GST-compliant tax invoices with HSN codes and CGST/SGST split.",
        "status": "draft",
    },
]

# 6 months (Jul-Dec 2026) of weekly order quantities; Oct & Nov are festive months.
WEEKLY_USAGE_BY_MONTH: dict[tuple[int, int], tuple[int, int, int, int]] = {
    (2026, 7): (980, 1020, 1050, 1010),
    (2026, 8): (1040, 1080, 1100, 1060),
    (2026, 9): (1120, 1150, 1100, 1130),
    (2026, 10): (1450, 1520, 1580, 1500),  # Festive bump (Diwali)
    (2026, 11): (1500, 1600, 1550, 1480),  # Festive bump (Wedding season)
    (2026, 12): (1100, 1080, 1140, 1090),
}


def reseed(db: Session | None = None) -> None:
    """Delete existing demo rows and insert fresh demo data."""
    owns_session = db is None
    session = SessionLocal() if db is None else db
    try:
        session.execute(delete(Invoice))
        session.execute(delete(UsageRecord))
        session.execute(delete(Subscription))
        session.execute(delete(Requirement))
        session.execute(delete(Project))
        session.execute(delete(ClientSystem))
        session.execute(delete(Client))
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
        employees_by_role: dict[str, Employee] = {}
        for emp in DEMO_EMPLOYEES:
            employee = Employee(
                name=emp["name"],
                email=emp["email"],
                password_hash=hashed,
                role_id=existing_roles[emp["role"]].id,
                is_active=True,
            )
            session.add(employee)
            session.flush()
            employees_by_role.setdefault(emp["role"], employee)

        client = Client(
            name="Prudent Clothing",
            contact_name="Ritu Kapoor",
            contact_email="ritu@prudentclothing.local",
            status="active",
        )
        session.add(client)
        session.flush()

        system = ClientSystem(
            client_id=client.id,
            name="Prudent Clothing Management System",
            type="ERP",
            status="active",
        )
        session.add(system)
        session.flush()

        project = Project(
            client_system_id=system.id,
            name="Prudent Clothing Core Rollout",
            stage="development",
        )
        session.add(project)
        session.flush()

        author_id = employees_by_role["Developer"].id
        for req in DEMO_REQUIREMENTS:
            session.add(
                Requirement(
                    project_id=project.id,
                    title=req["title"],
                    description=req["description"],
                    status=req["status"],
                    created_by=author_id,
                )
            )

        subscription = Subscription(
            client_id=client.id,
            billing_unit="orders processed",
            rate=4,
            status="active",
        )
        session.add(subscription)
        session.flush()

        month_statuses = {
            (2026, 7): "paid",
            (2026, 8): "paid",
            (2026, 9): "overdue",
            (2026, 10): "paid",
            (2026, 11): "sent",
            (2026, 12): "draft",
        }

        weekly_days = (1, 8, 15, 22)
        for (year, month), quantities in WEEKLY_USAGE_BY_MONTH.items():
            month_records: list[UsageRecord] = []
            for day, qty in zip(weekly_days, quantities):
                rec = UsageRecord(
                    subscription_id=subscription.id,
                    quantity=qty,
                    recorded_date=date(year, month, day),
                )
                session.add(rec)
                month_records.append(rec)

            total_usage, total_amount = calculate_invoice(subscription, month_records)
            last_day = monthrange(year, month)[1]
            session.add(
                Invoice(
                    client_id=client.id,
                    subscription_id=subscription.id,
                    period_start=date(year, month, 1),
                    period_end=date(year, month, last_day),
                    total_usage=total_usage,
                    total_amount=total_amount,
                    status=month_statuses[(year, month)],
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
    print("Reseeded demo employees, client, project, requirements, subscription, and usage records.")
