"""
Pure analytics calculations: no database, no web framework.

Why bucket in Python instead of SQL GROUP BY?
"Per day" must mean the USER's day (midnight in Asia/Kolkata, not in UTC),
including daylight-saving changes elsewhere. MySQL can only do that with
its time zone tables loaded (CONVERT_TZ), which Windows installs don't
have by default. So SQL does the heavy filtering (one user, one time range,
indexed) and returns small rows; Python's zoneinfo does the calendar maths.
Volumes are small: alerts are at most a few hundred per user per day.

All datetimes coming in are naive UTC (as stored in MySQL).
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

ISSUES = ("shoulder", "head", "neck")
MIN_HOURS_FOR_RATE = 0.1  # below 6 minutes of monitoring a rate is noise
SLICE = timedelta(minutes=15)  # every real UTC offset is a multiple of 15 min


@dataclass(frozen=True)
class Period:
    start: datetime          # naive UTC, inclusive (local midnight of the first day)
    end: datetime            # naive UTC, exclusive (now)
    first_day: date          # local calendar date of `start`
    days: int
    tz: ZoneInfo


def _local_midnight_utc(day: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)


def to_local(utc_naive: datetime, tz: ZoneInfo) -> datetime:
    return utc_naive.replace(tzinfo=timezone.utc).astimezone(tz)


def period_for(days: int, tz_name: str, now_utc: datetime) -> Period:
    """The last `days` local calendar days, including today, up to now."""
    tz = ZoneInfo(tz_name)
    today = to_local(now_utc, tz).date()
    first_day = today - timedelta(days=days - 1)
    return Period(start=_local_midnight_utc(first_day, tz), end=now_utc, first_day=first_day, days=days, tz=tz)


def previous_period(period: Period) -> Period:
    """The same number of whole days immediately before `period`."""
    first_day = period.first_day - timedelta(days=period.days)
    return Period(start=_local_midnight_utc(first_day, period.tz), end=period.start,
                  first_day=first_day, days=period.days, tz=period.tz)


# --- buckets ---------------------------------------------------------------

def bucket_start(day: date, bucket: str) -> date:
    if bucket == "day":
        return day
    if bucket == "week":
        return day - timedelta(days=day.weekday())  # ISO week: Monday
    if bucket == "month":
        return day.replace(day=1)
    raise ValueError(f"unknown bucket {bucket!r}")


def bucket_keys(period: Period, bucket: str) -> list[date]:
    """Every bucket in the period, in order, so empty ones show as zero."""
    last_day = to_local(period.end - timedelta(microseconds=1), period.tz).date()
    keys, day = [], period.first_day
    while day <= last_day:
        key = bucket_start(day, bucket)
        if not keys or keys[-1] != key:
            keys.append(key)
        day += timedelta(days=1)
    return keys


# --- monitored time --------------------------------------------------------

def session_slices(started_at: datetime, wall_end: datetime, active_seconds: float,
                   clip_start: datetime, clip_end: datetime, tz: ZoneInfo):
    """
    Spreads a session's active seconds evenly over its wall-clock span, in
    15-minute UTC slices, and yields (local start of slice, seconds) for the
    part inside [clip_start, clip_end). A 9 pm - 1 am session therefore counts
    toward both days, and a session that began before the period counts only
    for the part inside it.
    """
    if wall_end <= started_at:
        if clip_start <= started_at < clip_end and active_seconds > 0:
            yield to_local(started_at, tz), float(active_seconds)
        return

    rate = active_seconds / (wall_end - started_at).total_seconds()  # active per wall second
    begin, finish = max(started_at, clip_start), min(wall_end, clip_end)
    cursor = begin
    while cursor < finish:
        # next 15-minute boundary in UTC
        aligned = cursor.replace(minute=(cursor.minute // 15) * 15, second=0, microsecond=0) + SLICE
        piece_end = min(aligned, finish)
        seconds = (piece_end - cursor).total_seconds() * rate
        if seconds > 0:
            yield to_local(cursor, tz), seconds
        cursor = piece_end


def _rate(alerts: int, hours: float) -> float | None:
    return round(alerts / hours, 2) if hours >= MIN_HOURS_FOR_RATE else None


def _hours(seconds: float) -> float:
    return round(seconds / 3600, 2)


def dominant_issue(counts: dict) -> str | None:
    best = max(ISSUES, key=lambda k: counts.get(k, 0))
    return best if counts.get(best, 0) > 0 else None


# --- aggregations ----------------------------------------------------------

def _issue_counts(events) -> dict:
    counts = Counter()
    for e in events:
        for issue in ISSUES:
            if e[issue]:
                counts[issue] += 1
    return {issue: counts.get(issue, 0) for issue in ISSUES}


def _monitored_seconds(sessions, period: Period, key=None) -> dict:
    """Seconds per key(local_dt); key=None sums everything under None."""
    totals = defaultdict(float)
    for s in sessions:
        for local_dt, seconds in session_slices(s["started_at"], s["wall_end"], s["active_seconds"],
                                                period.start, period.end, period.tz):
            totals[key(local_dt) if key else None] += seconds
    return totals


def summarize(events, sessions, period: Period) -> dict:
    events = [e for e in events if period.start <= e["occurred_at"] < period.end]
    seconds = _monitored_seconds(sessions, period)[None]
    by_issue = _issue_counts(events)
    return {
        "alerts": len(events),
        "monitored_hours": _hours(seconds),
        "alerts_per_hour": _rate(len(events), seconds / 3600),
        "by_issue": by_issue,
        "dominant_issue": dominant_issue(by_issue),
    }


def timeseries(events, sessions, period: Period, bucket: str) -> list[dict]:
    keys = bucket_keys(period, bucket)
    alerts = defaultdict(list)
    for e in events:
        if period.start <= e["occurred_at"] < period.end:
            alerts[bucket_start(to_local(e["occurred_at"], period.tz).date(), bucket)].append(e)
    seconds = _monitored_seconds(sessions, period, key=lambda dt: bucket_start(dt.date(), bucket))

    rows = []
    for key in keys:
        bucket_events = alerts.get(key, [])
        rows.append({
            "period": key.isoformat(),
            "alerts": len(bucket_events),
            "monitored_hours": _hours(seconds.get(key, 0.0)),
            "alerts_per_hour": _rate(len(bucket_events), seconds.get(key, 0.0) / 3600),
            **_issue_counts(bucket_events),
        })
    return rows


def hourly(events, sessions, period: Period) -> list[dict]:
    """Alerts per monitored hour for each local hour of the day (0-23)."""
    alerts = Counter(to_local(e["occurred_at"], period.tz).hour
                     for e in events if period.start <= e["occurred_at"] < period.end)
    seconds = _monitored_seconds(sessions, period, key=lambda dt: dt.hour)
    return [{
        "hour": h,
        "alerts": alerts.get(h, 0),
        "monitored_hours": _hours(seconds.get(h, 0.0)),
        "alerts_per_hour": _rate(alerts.get(h, 0), seconds.get(h, 0.0) / 3600),
    } for h in range(24)]


def change_percent(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous == 0:
        return None
    return round((current - previous) / previous * 100, 1)


def compare(events, sessions, period: Period, setups: dict, calibration_versions: dict) -> dict:
    """
    setups: {setup_id: name}; calibration_versions: {calibration_id: (setup_id, version)}.
    Returns per-setup totals and per-calibration-version rates.
    """
    per_setup, per_version = [], []
    for setup_id, name in setups.items():
        s_events = [e for e in events if e["setup_id"] == setup_id]
        s_sessions = [s for s in sessions if s["setup_id"] == setup_id]
        per_setup.append({"setup_id": setup_id, "name": name, **summarize(s_events, s_sessions, period)})

    for calibration_id, (setup_id, version) in sorted(calibration_versions.items(),
                                                      key=lambda kv: (kv[1][0], kv[1][1])):
        if setup_id not in setups:
            continue
        c_events = [e for e in events if e["calibration_id"] == calibration_id]
        c_sessions = [s for s in sessions if s["calibration_id"] == calibration_id]
        if not c_sessions and not c_events:
            continue
        summary = summarize(c_events, c_sessions, period)
        per_version.append({"setup_id": setup_id, "name": setups[setup_id], "version": version,
                            "alerts": summary["alerts"], "monitored_hours": summary["monitored_hours"],
                            "alerts_per_hour": summary["alerts_per_hour"]})
    return {"setups": per_setup, "calibration_versions": per_version}
