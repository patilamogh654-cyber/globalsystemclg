from collections import defaultdict
from datetime import datetime, timedelta, timezone
import time

import bcrypt
import jwt
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

# Rule: All configuration must come from app.config.settings; never read os.environ directly.
from app.config import settings
from app.models import Employee
from app.repositories.employee_repository import get_employee_by_email

JWT_ALGORITHM = "HS256"
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_WINDOW_SECONDS = 60

_failed_attempts: dict[str, list[float]] = defaultdict(list)


def reset_login_rate_limiter() -> None:
    """Clear in-memory failed login attempt tracking (used in tests)."""
    _failed_attempts.clear()


def _prune_attempts(key: str, now: float) -> list[float]:
    cutoff = now - LOCKOUT_WINDOW_SECONDS
    recent = [ts for ts in _failed_attempts[key] if ts > cutoff]
    _failed_attempts[key] = recent
    return recent


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))


def create_access_token(employee_id: int, role: str) -> str:
    """Create a signed JWT containing employee id and role name."""
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": str(employee_id),
        "role": role,
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def authenticate_employee(db: Session, email: str, password: str) -> Employee:
    """Validate employee credentials with basic rate limiting/lockout."""
    key = email.strip().lower()
    now = time.monotonic()
    recent = _prune_attempts(key, now)
    if len(recent) >= MAX_LOGIN_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
        )

    employee = get_employee_by_email(db, email)
    if (
        employee is None
        or not employee.is_active
        or not verify_password(password, employee.password_hash)
    ):
        _failed_attempts[key].append(now)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    _failed_attempts.pop(key, None)
    return employee
