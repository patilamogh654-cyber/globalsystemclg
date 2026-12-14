from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# RULE: app/config.py is the ONLY module allowed to read environment variables / .env.
# No other file in this codebase may import or read os.environ directly.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
PLACEHOLDER_JWT_SECRET = "your-jwt-secret-here"


class Settings(BaseSettings):
    """Application settings loaded from .env."""

    DATABASE_URL: str
    JWT_SECRET: str
    JWT_EXPIRE_MINUTES: int = 60
    GEMINI_API_KEY: str
    ALLOWED_ORIGINS: str = "http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("JWT_SECRET")
    @classmethod
    def reject_placeholder_jwt_secret(cls, value: str) -> str:
        if not value or value.strip() == PLACEHOLDER_JWT_SECRET:
            raise ValueError(
                "JWT_SECRET must be set to a real secret and cannot use the .env.example placeholder."
            )
        return value

    @field_validator("ALLOWED_ORIGINS")
    @classmethod
    def reject_wildcard_origin(cls, value: str) -> str:
        origins = [o.strip() for o in value.split(",") if o.strip()]
        if "*" in origins:
            raise ValueError("ALLOWED_ORIGINS cannot contain wildcard '*'.")
        return value

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]


settings = Settings()
