"""
Analytics use cases: fetch the user's rows for a period (SQL), then
compute with analytics_math (Python). Shared by the analytics routes, the
recommendation prompt and the assistant's tools.
"""

from app.db import utc_now
from app.errors import ApiError
from app.repositories import analytics as analytics_repo
from app.repositories import setups as setups_repo
from app.services import analytics_math as am


def _setup_scope(cur, user_id: int, setup_id: int | None) -> list[int] | None:
    if setup_id is None:
        return None  # all of the user's setups
    setups_repo.get_setup(cur, user_id, setup_id)  # 404 if not the user's
    return [setup_id]


def _rows(cur, user_id: int, period: am.Period, setup_ids):
    events = analytics_repo.fetch_events(cur, user_id, period.start, period.end, setup_ids)
    sessions = analytics_repo.fetch_sessions(cur, user_id, period.start, period.end, setup_ids)
    return events, sessions


def summary(cur, user_id: int, tz: str, days: int, setup_id: int | None = None) -> dict:
    scope = _setup_scope(cur, user_id, setup_id)
    period = am.period_for(days, tz, utc_now())
    previous = am.previous_period(period)

    # One query pair covers both periods; analytics_math filters by time.
    events = analytics_repo.fetch_events(cur, user_id, previous.start, period.end, scope)
    sessions = analytics_repo.fetch_sessions(cur, user_id, previous.start, period.end, scope)

    now = am.summarize(events, sessions, period)
    before = am.summarize(events, sessions, previous)
    return {
        "days": days,
        "setup_id": setup_id,
        "from_date": period.first_day.isoformat(),
        **now,
        "previous": {"alerts": before["alerts"], "monitored_hours": before["monitored_hours"],
                     "alerts_per_hour": before["alerts_per_hour"]},
        "alerts_per_hour_change_percent": am.change_percent(now["alerts_per_hour"], before["alerts_per_hour"]),
    }


def timeseries(cur, user_id: int, tz: str, days: int, bucket: str, setup_id: int | None = None) -> dict:
    scope = _setup_scope(cur, user_id, setup_id)
    period = am.period_for(days, tz, utc_now())
    events, sessions = _rows(cur, user_id, period, scope)
    return {"days": days, "bucket": bucket, "setup_id": setup_id,
            "points": am.timeseries(events, sessions, period, bucket)}


def hourly(cur, user_id: int, tz: str, days: int, setup_id: int | None = None) -> dict:
    scope = _setup_scope(cur, user_id, setup_id)
    period = am.period_for(days, tz, utc_now())
    events, sessions = _rows(cur, user_id, period, scope)
    return {"days": days, "setup_id": setup_id, "hours": am.hourly(events, sessions, period)}


def compare(cur, user_id: int, tz: str, days: int, setup_ids: list[int]) -> dict:
    unique_ids = list(dict.fromkeys(setup_ids))
    if not 2 <= len(unique_ids) <= 6:
        raise ApiError(422, "validation_failed", "Some fields need attention.",
                       {"setup_ids": "Choose between 2 and 6 different setups."})
    names = analytics_repo.setup_names(cur, user_id, unique_ids)
    if len(names) != len(unique_ids):
        raise ApiError(404, "setup_not_found", "One of those setups was not found.")

    period = am.period_for(days, tz, utc_now())
    events, sessions = _rows(cur, user_id, period, unique_ids)
    versions = analytics_repo.calibration_versions(cur, user_id, unique_ids)
    result = am.compare(events, sessions, period, {i: names[i] for i in unique_ids}, versions)

    bucket = "day" if days <= 30 else "week" if days <= 90 else "month"
    trends = []
    for setup_id in unique_ids:
        s_events = [e for e in events if e["setup_id"] == setup_id]
        s_sessions = [s for s in sessions if s["setup_id"] == setup_id]
        trends.append({"setup_id": setup_id, "name": names[setup_id],
                       "points": am.timeseries(s_events, s_sessions, period, bucket)})
    return {"days": days, "bucket": bucket, **result, "trends": trends}
