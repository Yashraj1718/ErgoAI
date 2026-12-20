from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.config import get_settings
from app.db import get_cursor
from app.repositories import monitoring as monitoring_repo
from app.schemas.monitoring import (
    EventCreate,
    EventOut,
    Heartbeat,
    Page,
    SessionEnd,
    SessionOut,
    SessionStart,
    SessionStarted,
)
from app.security.deps import current_user
from app.security.sessions import CurrentUser

router = APIRouter(tags=["monitoring"])

Id = Annotated[int, Path(ge=1, le=2**63 - 1)]
HEARTBEAT_INTERVAL_SECONDS = 60


def _page(rows: list[dict], limit: int) -> dict:
    # We fetched limit + 1 rows: if the extra one exists, there is a next page.
    has_more = len(rows) > limit
    items = rows[:limit]
    return {"items": items, "next_cursor": items[-1]["id"] if has_more else None}


@router.post("/monitoring/sessions", response_model=SessionStarted, status_code=status.HTTP_201_CREATED)
def start_session(body: SessionStart, user: CurrentUser = Depends(current_user)):
    timeout = get_settings().monitoring_timeout_seconds
    with get_cursor(commit=True) as cur:
        started = monitoring_repo.start_session(cur, user.id, body.setup_id, timeout)
    return {**started, "heartbeat_interval_seconds": HEARTBEAT_INTERVAL_SECONDS, "timeout_seconds": timeout}


@router.post("/monitoring/sessions/{session_id}/heartbeat", status_code=status.HTTP_204_NO_CONTENT)
def heartbeat(body: Heartbeat, session_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        monitoring_repo.heartbeat(cur, user.id, session_id, body.active_seconds,
                                  get_settings().monitoring_timeout_seconds)


@router.post("/monitoring/sessions/{session_id}/end", status_code=status.HTTP_204_NO_CONTENT)
def end_session(session_id: Id, body: SessionEnd | None = None, user: CurrentUser = Depends(current_user)):
    active = body.active_seconds if body else None
    with get_cursor(commit=True) as cur:
        monitoring_repo.end_session(cur, user.id, session_id, active, get_settings().monitoring_timeout_seconds)


@router.post("/monitoring/sessions/{session_id}/events", response_model=EventOut,
             status_code=status.HTTP_201_CREATED)
def record_event(body: EventCreate, session_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        event_id = monitoring_repo.record_event(cur, user.id, session_id, body.model_dump(),
                                                get_settings().monitoring_timeout_seconds)
        return monitoring_repo.get_event(cur, user.id, event_id)


@router.get("/monitoring/sessions", response_model=Page[SessionOut])
def list_sessions(
    setup_id: Annotated[int | None, Query(ge=1)] = None,
    cursor: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    user: CurrentUser = Depends(current_user),
):
    with get_cursor() as cur:
        rows = monitoring_repo.list_sessions(cur, user.id, setup_id, cursor, limit + 1)
    return _page(rows, limit)


@router.get("/events", response_model=Page[EventOut])
def list_events(
    setup_id: Annotated[int | None, Query(ge=1)] = None,
    cursor: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    since: datetime | None = None,
    until: datetime | None = None,
    user: CurrentUser = Depends(current_user),
):
    with get_cursor() as cur:
        rows = monitoring_repo.list_events(cur, user.id, setup_id, cursor, limit + 1,
                                           _to_utc_naive(since), _to_utc_naive(until))
    return _page(rows, limit)


def _to_utc_naive(value: datetime | None) -> datetime | None:
    """Query datetimes may carry any offset; the DB stores naive UTC."""
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value
