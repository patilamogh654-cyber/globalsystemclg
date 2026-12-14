from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health_check() -> dict[str, str]:
    """Public health check endpoint."""
    return {"status": "ok"}
