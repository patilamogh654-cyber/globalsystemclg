from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.client import (
    ClientCreate,
    ClientResponse,
    ClientSystemCreate,
    ClientSystemResponse,
    ClientSystemUpdate,
    ClientUpdate,
)
from app.services.client_service import (
    create_client_record,
    create_client_system_record,
    list_all_client_systems,
    list_all_clients,
    update_client_record,
    update_client_system_record,
)

ALL_ROLES = ("Admin", "PM", "Developer", "Finance")
WRITE_ROLES = ("Admin", "PM")

router = APIRouter(tags=["clients"])


@router.get(
    "/clients",
    response_model=list[ClientResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_clients(db: Session = Depends(get_db)) -> list[ClientResponse]:
    """List all clients (all authenticated roles)."""
    return list_all_clients(db)


@router.post(
    "/clients",
    response_model=ClientResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(*WRITE_ROLES))],
)
def create_client(
    payload: ClientCreate,
    db: Session = Depends(get_db),
) -> ClientResponse:
    """Create a client (Admin and PM only)."""
    return create_client_record(db, payload)


@router.patch(
    "/clients/{client_id}",
    response_model=ClientResponse,
    dependencies=[Depends(require_role(*WRITE_ROLES))],
)
def patch_client(
    client_id: int,
    payload: ClientUpdate,
    db: Session = Depends(get_db),
) -> ClientResponse:
    """Update a client (Admin and PM only)."""
    return update_client_record(db, client_id, payload)


@router.get(
    "/client-systems",
    response_model=list[ClientSystemResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_client_systems(
    client_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[ClientSystemResponse]:
    """List client systems (all authenticated roles)."""
    return list_all_client_systems(db, client_id=client_id)


@router.post(
    "/client-systems",
    response_model=ClientSystemResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(*WRITE_ROLES))],
)
def create_client_system(
    payload: ClientSystemCreate,
    db: Session = Depends(get_db),
) -> ClientSystemResponse:
    """Create a client system (Admin and PM only)."""
    return create_client_system_record(db, payload)


@router.patch(
    "/client-systems/{system_id}",
    response_model=ClientSystemResponse,
    dependencies=[Depends(require_role(*WRITE_ROLES))],
)
def patch_client_system(
    system_id: int,
    payload: ClientSystemUpdate,
    db: Session = Depends(get_db),
) -> ClientSystemResponse:
    """Update a client system (Admin and PM only)."""
    return update_client_system_record(db, system_id, payload)
