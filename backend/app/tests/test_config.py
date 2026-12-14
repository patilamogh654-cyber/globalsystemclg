import pytest
from pydantic import ValidationError

from app.config import PLACEHOLDER_JWT_SECRET, Settings


def test_app_refuses_placeholder_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="placeholder"):
        Settings(
            DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/db",
            JWT_SECRET=PLACEHOLDER_JWT_SECRET,
            JWT_EXPIRE_MINUTES=60,
            GEMINI_API_KEY="test-key",
            ALLOWED_ORIGINS="http://localhost:3000",
        )


def test_app_refuses_wildcard_cors_origin() -> None:
    with pytest.raises(ValidationError, match="wildcard"):
        Settings(
            DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/db",
            JWT_SECRET="a-very-strong-secret-key-at-least-32-chars",
            JWT_EXPIRE_MINUTES=60,
            GEMINI_API_KEY="test-key",
            ALLOWED_ORIGINS="*",
        )
