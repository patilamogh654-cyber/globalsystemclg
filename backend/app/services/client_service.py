from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Client, ClientSystem
from app.repositories.client_repository import (
    get_client_by_id,
    get_client_system_by_id,
    list_client_systems,
    list_clients,
    save_client,
    save_client_system,
)
from app.schemas.client import (
    ClientCreate,
    ClientSystemCreate,
    ClientSystemUpdate,
    ClientUpdate,
)


def create_client_record(db: Session, payload: ClientCreate) -> Client:
    """Create a new client."""
    client = Client(
        name=payload.name,
        contact_name=payload.contact_name,
        contact_email=payload.contact_email,
        status=payload.status,
    )
    return save_client(db, client)


def list_all_clients(db: Session) -> list[Client]:
    """List all clients."""
    return list_clients(db)


def update_client_record(db: Session, client_id: int, payload: ClientUpdate) -> Client:
    """Partially update an existing client."""
    client = get_client_by_id(db, client_id)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )

    for field in ("name", "contact_name", "contact_email", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(client, field, value)

    return save_client(db, client)


def create_client_system_record(
    db: Session, payload: ClientSystemCreate
) -> ClientSystem:
    """Create a new client system after verifying parent client exists."""
    if get_client_by_id(db, payload.client_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid client_id",
        )

    system = ClientSystem(
        client_id=payload.client_id,
        name=payload.name,
        type=payload.type,
        status=payload.status,
    )
    return save_client_system(db, system)


def list_all_client_systems(
    db: Session, client_id: int | None = None
) -> list[ClientSystem]:
    """List client systems."""
    return list_client_systems(db, client_id=client_id)


def update_client_system_record(
    db: Session, system_id: int, payload: ClientSystemUpdate
) -> ClientSystem:
    """Partially update an existing client system."""
    system = get_client_system_by_id(db, system_id)
    if system is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ClientSystem not found",
        )

    if payload.client_id is not None:
        if get_client_by_id(db, payload.client_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid client_id",
            )
        system.client_id = payload.client_id

    for field in ("name", "type", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(system, field, value)

    return save_client_system(db, system)
