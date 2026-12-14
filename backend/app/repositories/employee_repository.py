from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Employee, Role


def get_employee_by_email(db: Session, email: str) -> Employee | None:
    """Fetch an employee by email with their role loaded."""
    stmt = select(Employee).options(joinedload(Employee.role)).where(Employee.email == email)
    return db.scalar(stmt)


def get_employee_by_id(db: Session, employee_id: int) -> Employee | None:
    """Fetch an employee by primary key with their role loaded."""
    stmt = select(Employee).options(joinedload(Employee.role)).where(Employee.id == employee_id)
    return db.scalar(stmt)


def list_employees(db: Session) -> list[Employee]:
    """Return all employees ordered by id."""
    stmt = select(Employee).order_by(Employee.id)
    return list(db.scalars(stmt).all())


def get_role_by_id(db: Session, role_id: int) -> Role | None:
    """Fetch a role by primary key."""
    return db.get(Role, role_id)


def save_employee(db: Session, employee: Employee) -> Employee:
    """Persist an employee record and refresh it."""
    db.add(employee)
    db.commit()
    db.refresh(employee)
    return employee
