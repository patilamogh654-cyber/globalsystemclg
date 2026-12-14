from pydantic import BaseModel, ConfigDict


class ClientCreate(BaseModel):
    """Payload to create a client."""

    name: str
    contact_name: str
    contact_email: str
    status: str = "active"


class ClientUpdate(BaseModel):
    """Payload to partially update a client."""

    name: str | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    status: str | None = None


class ClientResponse(BaseModel):
    """Public client response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    contact_name: str
    contact_email: str
    status: str


class ClientSystemCreate(BaseModel):
    """Payload to create a client system."""

    client_id: int
    name: str
    type: str
    status: str = "active"


class ClientSystemUpdate(BaseModel):
    """Payload to partially update a client system."""

    client_id: int | None = None
    name: str | None = None
    type: str | None = None
    status: str | None = None


class ClientSystemResponse(BaseModel):
    """Public client system response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    name: str
    type: str
    status: str
