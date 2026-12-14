from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.auth import CurrentEmployee, LoginRequest, TokenResponse
from app.services.auth_service import authenticate_employee, create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate an employee with email and password and return a JWT."""
    employee = authenticate_employee(db, payload.email, payload.password)
    token = create_access_token(employee_id=employee.id, role=employee.role.name)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=CurrentEmployee)
def read_current_employee(
    current_employee: CurrentEmployee = Depends(require_role()),
) -> CurrentEmployee:
    """Return the authenticated employee's id, email, and role."""
    return current_employee
