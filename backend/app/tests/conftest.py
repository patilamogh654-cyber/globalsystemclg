import pytest

from app.services.auth_service import reset_login_rate_limiter


@pytest.fixture(autouse=True)
def _clear_login_rate_limiter() -> None:
    """Ensure in-memory login rate-limit state does not leak across tests."""
    reset_login_rate_limiter()
