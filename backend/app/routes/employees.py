from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.employee import EmployeeCreate, EmployeeResponse, EmployeeUpdate
from app.services.employee_service import (
    create_employee_record,
    list_all_employees,
    update_employee_record,
)

router = APIRouter(
    prefix="/employees",
    tags=["employees"],
    dependencies=[Depends(require_role("Admin"))],
)


@router.post("", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
) -> EmployeeResponse:
    """Create an employee (Admin only)."""
    return create_employee_record(db, payload)


@router.get("", response_model=list[EmployeeResponse])
def get_employees(db: Session = Depends(get_db)) -> list[EmployeeResponse]:
    """List all employees (Admin only)."""
    return list_all_employees(db)


@router.patch("/{employee_id}", response_model=EmployeeResponse)
def patch_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    db: Session = Depends(get_db),
) -> EmployeeResponse:
    """Update employee fields or deactivate an employee (Admin only)."""
    return update_employee_record(db, employee_id, payload)
