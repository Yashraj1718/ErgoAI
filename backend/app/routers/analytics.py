"""
Analytics endpoints. Omitting setup_id means "all of my setups combined".
Every response is computed for the signed-in user only, in their time zone.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AfterValidator

from app.db import get_cursor
from app.errors import ApiError
from app.services import analytics
from app.security.deps import current_user
from app.security.sessions import CurrentUser

router = APIRouter(prefix="/analytics", tags=["analytics"])

ALLOWED_DAYS = (7, 30, 90, 365)


def _allowed_days(value: int) -> int:
    # Query strings arrive as text; pydantic turns "30" into 30, then we
    # check the set. (A Literal[7, 30, ...] type would reject the string "30".)
    if value not in ALLOWED_DAYS:
        raise ValueError("Choose 7, 30, 90 or 365 days.")
    return value


Days = Annotated[int, Query(description="Last N local days, including today"), AfterValidator(_allowed_days)]
SetupId = Annotated[int | None, Query(ge=1)]


@router.get("/summary")
def summary(days: Days = 7, setup_id: SetupId = None, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        return analytics.summary(cur, user.id, user.timezone, days, setup_id)


@router.get("/timeseries")
def timeseries(days: Days = 30, bucket: Literal["day", "week", "month"] = "day",
               setup_id: SetupId = None, user: CurrentUser = Depends(current_user)):
    if bucket == "day" and days == 365:
        raise ApiError(422, "validation_failed", "Some fields need attention.",
                       {"bucket": "Use week or month buckets for a full year."})
    with get_cursor() as cur:
        return analytics.timeseries(cur, user.id, user.timezone, days, bucket, setup_id)


@router.get("/breakdown")
def breakdown(days: Days = 7, setup_id: SetupId = None, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        s = analytics.summary(cur, user.id, user.timezone, days, setup_id)
    return {"days": days, "setup_id": setup_id, "by_issue": s["by_issue"], "dominant_issue": s["dominant_issue"]}


@router.get("/hourly")
def hourly(days: Days = 30, setup_id: SetupId = None, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        return analytics.hourly(cur, user.id, user.timezone, days, setup_id)


@router.get("/compare")
def compare(
    setup_ids: Annotated[str, Query(description="Comma-separated setup ids, 2 to 6", max_length=200)],
    days: Days = 30,
    user: CurrentUser = Depends(current_user),
):
    try:
        ids = [int(part) for part in setup_ids.split(",") if part.strip()]
    except ValueError as e:
        raise ApiError(422, "validation_failed", "Some fields need attention.",
                       {"setup_ids": "Use comma-separated numbers, e.g. 3,7."}) from e
    if any(i < 1 for i in ids):
        raise ApiError(422, "validation_failed", "Some fields need attention.",
                       {"setup_ids": "Setup ids are positive numbers."})
    with get_cursor() as cur:
        return analytics.compare(cur, user.id, user.timezone, days, ids)
