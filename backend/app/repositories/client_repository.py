from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Client, ClientSystem


def get_client_by_id(db: Session, client_id: int) -> Client | None:
    """Fetch a client by primary key."""
    return db.get(Client, client_id)


def list_clients(db: Session) -> list[Client]:
    """Return all clients ordered by id."""
    return list(db.scalars(select(Client).order_by(Client.id)).all())


def save_client(db: Session, client: Client) -> Client:
    """Persist a client record and refresh it."""
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


def get_client_system_by_id(db: Session, system_id: int) -> ClientSystem | None:
    """Fetch a client system by primary key."""
    return db.get(ClientSystem, system_id)


def list_client_systems(db: Session, client_id: int | None = None) -> list[ClientSystem]:
    """Return client systems ordered by id, optionally filtered by client_id."""
    stmt = select(ClientSystem).order_by(ClientSystem.id)
    if client_id is not None:
        stmt = stmt.where(ClientSystem.client_id == client_id)
    return list(db.scalars(stmt).all())


def save_client_system(db: Session, system: ClientSystem) -> ClientSystem:
    """Persist a client system record and refresh it."""
    db.add(system)
    db.commit()
    db.refresh(system)
    return system
