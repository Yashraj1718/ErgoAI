from fastapi import APIRouter

from app.db import get_cursor

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    """Liveness: the process is up. Never touches the database."""
    return {"status": "ok"}


@router.get("/health/ready")
def ready():
    """Readiness: the database answers. A DB outage becomes a 503."""
    with get_cursor() as cur:
        cur.execute("SELECT 1 AS ok")
        cur.fetchone()
    return {"status": "ready"}
