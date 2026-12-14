from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Employee
from app.repositories.employee_repository import (
    get_employee_by_email,
    get_employee_by_id,
    get_role_by_id,
    list_employees,
    save_employee,
)
from app.schemas.employee import EmployeeCreate, EmployeeUpdate
from app.services.auth_service import hash_password


def create_employee_record(db: Session, payload: EmployeeCreate) -> Employee:
    """Create a new employee with a bcrypt-hashed password."""
    if get_employee_by_email(db, payload.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )
    if get_role_by_id(db, payload.role_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid role_id",
        )

    employee = Employee(
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role_id=payload.role_id,
        is_active=payload.is_active,
    )
    return save_employee(db, employee)


def list_all_employees(db: Session) -> list[Employee]:
    """List all employees."""
    return list_employees(db)


def update_employee_record(
    db: Session, employee_id: int, payload: EmployeeUpdate
) -> Employee:
    """Update employee fields and/or active status."""
    employee = get_employee_by_id(db, employee_id)
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    if payload.email is not None and payload.email != employee.email:
        if get_employee_by_email(db, payload.email) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )
        employee.email = payload.email

    if payload.role_id is not None:
        if get_role_by_id(db, payload.role_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid role_id",
            )
        employee.role_id = payload.role_id

    if payload.name is not None:
        employee.name = payload.name
    if payload.password is not None:
        employee.password_hash = hash_password(payload.password)
    if payload.is_active is not None:
        employee.is_active = payload.is_active

    return save_employee(db, employee)
