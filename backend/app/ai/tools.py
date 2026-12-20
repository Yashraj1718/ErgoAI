"""
The assistant's tools: small, read-only functions the model may call.

SECURITY MODEL
- Tools are created per request by build_tools(user_id, tz). Each one is a
  closure that has already captured the signed-in user's id. The model can
  choose a setup_id or a number of days, but it has NO parameter for a
  user id, so no prompt ("show me user 5's data") can reach another user.
- Every setup_id the model passes is re-checked for ownership by the same
  service functions the API uses.
- Arguments are clamped or whitelisted. Values never become SQL text.
- Results are aggregates only.

The Gemini SDK reads each function's name, type hints and docstring to
describe the tool to the model, so the docstrings are written for the model.
"""

import functools

from app.db import get_cursor
from app.errors import ApiError
from app.repositories import analytics as analytics_repo
from app.repositories import setups as setups_repo
from app.services import analytics

ALLOWED_DAYS = (7, 30, 90, 365)
BUCKETS = {"day": "day", "week": "week", "month": "month"}  # whitelist, not string-building


def _days(value) -> int:
    """Clamp to the nearest allowed period."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return 7
    return min(ALLOWED_DAYS, key=lambda d: abs(d - value))


def _setup(value) -> int | None:
    try:
        value = int(value)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _safe(fn):
    """Turn our API errors into a result the model can read and recover from."""
    # functools.wraps copies the name, docstring and signature, which the
    # SDK reads to describe the tool to the model.
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ApiError as e:
            return {"error": e.message}
    return wrapper


def build_tools(user_id: int, tz: str) -> list:
    @_safe
    def list_setups() -> dict:
        """
        Lists the user's workstation setups with their ids, names, whether
        they are archived, current calibration version and the date they were
        last monitored. Call this first when the user mentions a setup by name.
        """
        with get_cursor() as cur:
            rows = setups_repo.list_setups(cur, user_id, include_archived=True)
        return {"setups": [{
            "id": r["id"], "name": r["name"], "archived": r["archived"],
            "calibration_version": r["current_calibration"]["version"] if r["current_calibration"] else None,
            "last_monitored": r["last_monitored_at"].date().isoformat() if r["last_monitored_at"] else None,
        } for r in rows]}

    @_safe
    def get_summary(days: int = 7, setup_id: int = 0) -> dict:
        """
        Totals for the last `days` days (7, 30, 90 or 365), for one setup
        (setup_id from list_setups) or all setups (setup_id = 0): number of
        posture alerts, monitored hours, alerts per monitored hour, counts by
        issue (shoulder, head, neck), and the previous period for comparison.
        """
        with get_cursor() as cur:
            s = analytics.summary(cur, user_id, tz, _days(days), _setup(setup_id))
        s.pop("setup_id", None)
        return s

    @_safe
    def get_alert_trend(bucket: str = "day", days: int = 30, setup_id: int = 0) -> dict:
        """
        Alerts and monitored hours per period. bucket is "day", "week" or
        "month"; days is 7, 30, 90 or 365; setup_id 0 means all setups.
        Use it for trends and for comparing this week with last week.
        """
        b = BUCKETS.get(str(bucket).lower(), "day")
        d = _days(days)
        if b == "day" and d == 365:
            b = "week"
        with get_cursor() as cur:
            t = analytics.timeseries(cur, user_id, tz, d, b, _setup(setup_id))
        return {"bucket": t["bucket"], "days": t["days"], "points": t["points"]}

    @_safe
    def get_violation_breakdown(days: int = 7, setup_id: int = 0) -> dict:
        """
        Counts of alerts by issue - shoulder tilt, head tilt, neck / forward
        lean - over the last `days` days, for one setup or all (setup_id 0).
        Use it to find which posture issue is most common.
        """
        with get_cursor() as cur:
            s = analytics.summary(cur, user_id, tz, _days(days), _setup(setup_id))
        return {"days": s["days"], "by_issue": s["by_issue"], "dominant_issue": s["dominant_issue"],
                "total_alerts": s["alerts"]}

    @_safe
    def compare_setups(days: int = 30) -> dict:
        """
        Compares all of the user's setups (up to 6) over the last `days` days:
        alerts per monitored hour, monitored hours and the dominant issue for
        each, plus per-calibration-version rates. Lower alerts per hour is better.
        """
        with get_cursor() as cur:
            ids = list(analytics_repo.setup_names(cur, user_id))[:6]
            if len(ids) < 2:
                return {"note": "The user has fewer than two setups, so there is nothing to compare."}
            result = analytics.compare(cur, user_id, tz, _days(days), ids)
        result.pop("trends", None)  # keep the tool result small
        return result

    @_safe
    def get_hourly_pattern(days: int = 30, setup_id: int = 0) -> dict:
        """
        Alerts per monitored hour for each hour of the day (0-23, the user's
        local time). Use it to answer "when does my posture get worse?".
        """
        with get_cursor() as cur:
            h = analytics.hourly(cur, user_id, tz, _days(days), _setup(setup_id))
        return {"days": h["days"], "hours": [x for x in h["hours"] if x["monitored_hours"] > 0 or x["alerts"]]}

    return [list_setups, get_summary, get_alert_trend, get_violation_breakdown, compare_setups, get_hourly_pattern]
