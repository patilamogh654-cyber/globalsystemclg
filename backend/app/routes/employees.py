from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.auth import CurrentEmployee
from app.schemas.employee import EmployeeCreate, EmployeeResponse, EmployeeUpdate
from app.services.audit_service import write_audit
from app.services.employee_service import (
    create_employee_record,
    list_all_employees,
    update_employee_record,
)

router = APIRouter(
    prefix="/employees",
    tags=["employees"],
)


@router.post("", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    current_employee: CurrentEmployee = Depends(require_role("Admin")),
    db: Session = Depends(get_db),
) -> EmployeeResponse:
    """Create an employee (Admin only)."""
    employee = create_employee_record(db, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="employee_created",
        entity_type="employee",
        entity_id=employee.id,
    )
    return employee


@router.get(
    "",
    response_model=list[EmployeeResponse],
    dependencies=[Depends(require_role("Admin"))],
)
def get_employees(db: Session = Depends(get_db)) -> list[EmployeeResponse]:
    """List all employees (Admin only)."""
    return list_all_employees(db)


@router.patch("/{employee_id}", response_model=EmployeeResponse)
def patch_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    current_employee: CurrentEmployee = Depends(require_role("Admin")),
    db: Session = Depends(get_db),
) -> EmployeeResponse:
    """Update employee fields or deactivate an employee (Admin only)."""
    employee = update_employee_record(db, employee_id, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="employee_updated",
        entity_type="employee",
        entity_id=employee.id,
    )
    return employee
