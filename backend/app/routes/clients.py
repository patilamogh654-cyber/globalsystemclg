from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.auth import CurrentEmployee
from app.schemas.client import (
    ClientCreate,
    ClientResponse,
    ClientSystemCreate,
    ClientSystemResponse,
    ClientSystemUpdate,
    ClientUpdate,
)
from app.services.audit_service import write_audit
from app.services.client_service import (
    create_client_record,
    create_client_system_record,
    list_all_client_systems,
    list_all_clients,
    update_client_record,
    update_client_system_record,
)

ALL_ROLES = ("Admin", "PM", "Developer", "Finance")
READ_ROLES = ("Admin", "PM", "Developer")
WRITE_ROLES = ("Admin", "PM")

router = APIRouter(tags=["clients"])


@router.get(
    "/clients",
    response_model=list[ClientResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_clients(db: Session = Depends(get_db)) -> list[ClientResponse]:
    """List clients (all authenticated roles)."""
    return list_all_clients(db)


@router.post(
    "/clients",
    response_model=ClientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_client(
    payload: ClientCreate,
    current_employee: CurrentEmployee = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> ClientResponse:
    """Create a client (Admin and PM only)."""
    client = create_client_record(db, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="client_created",
        entity_type="client",
        entity_id=client.id,
    )
    return client


@router.patch("/clients/{client_id}", response_model=ClientResponse)
def patch_client(
    client_id: int,
    payload: ClientUpdate,
    current_employee: CurrentEmployee = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> ClientResponse:
    """Update a client (Admin and PM only)."""
    client = update_client_record(db, client_id, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="client_updated",
        entity_type="client",
        entity_id=client.id,
    )
    return client


@router.get(
    "/client-systems",
    response_model=list[ClientSystemResponse],
    dependencies=[Depends(require_role(*READ_ROLES))],
)
def get_client_systems(
    client_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[ClientSystemResponse]:
    """List client systems (Admin, PM, and Developer)."""
    return list_all_client_systems(db, client_id=client_id)


@router.post(
    "/client-systems",
    response_model=ClientSystemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_client_system(
    payload: ClientSystemCreate,
    current_employee: CurrentEmployee = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> ClientSystemResponse:
    """Create a client system (Admin and PM only)."""
    system = create_client_system_record(db, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="client_system_created",
        entity_type="client_system",
        entity_id=system.id,
    )
    return system


@router.patch("/client-systems/{system_id}", response_model=ClientSystemResponse)
def patch_client_system(
    system_id: int,
    payload: ClientSystemUpdate,
    current_employee: CurrentEmployee = Depends(require_role(*WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> ClientSystemResponse:
    """Update a client system (Admin and PM only)."""
    system = update_client_system_record(db, system_id, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="client_system_updated",
        entity_type="client_system",
        entity_id=system.id,
    )
    return system
