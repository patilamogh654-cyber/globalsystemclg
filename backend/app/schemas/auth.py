from pydantic import BaseModel


class LoginRequest(BaseModel):
    """Credentials payload for employee login."""

    email: str
    password: str


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = "bearer"


class CurrentEmployee(BaseModel):
    """Authenticated employee details."""

    id: int
    email: str
    role: str
