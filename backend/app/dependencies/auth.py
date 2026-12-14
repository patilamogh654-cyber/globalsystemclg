from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.repositories.employee_repository import get_employee_by_id
from app.schemas.auth import CurrentEmployee
from app.services.auth_service import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def require_role(*roles: str) -> Callable[..., CurrentEmployee]:
    """Dependency factory that validates JWT auth and enforces allowed role names."""

    def dependency(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
        db: Session = Depends(get_db),
    ) -> CurrentEmployee:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers={"WWW-Authenticate": "Bearer"},
            )

        payload = decode_access_token(credentials.credentials)
        subject = payload.get("sub")
        token_role = payload.get("role")
        if subject is None or not isinstance(token_role, str):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
                headers={"WWW-Authenticate": "Bearer"},
            )

        try:
            employee_id = int(subject)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token subject",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        employee = get_employee_by_id(db, employee_id)
        if employee is None or not employee.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Employee not found or inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )

        actual_role = employee.role.name
        if roles and actual_role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )

        return CurrentEmployee(id=employee.id, email=employee.email, role=actual_role)

    return dependency
