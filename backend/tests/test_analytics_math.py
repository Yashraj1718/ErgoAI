"""Pure analytics tests - no database needed."""

from datetime import date, datetime

import pytest

from app.services import analytics_math as am

KOLKATA = "Asia/Kolkata"      # UTC+05:30, no daylight saving
NEW_YORK = "America/New_York"  # daylight saving changes


def ev(ts: str, setup_id=1, calibration_id=10, shoulder=False, head=False, neck=True):
    return {"occurred_at": datetime.fromisoformat(ts), "setup_id": setup_id,
            "calibration_id": calibration_id, "shoulder": shoulder, "head": head, "neck": neck}


def sess(start: str, end: str, active: float, setup_id=1, calibration_id=10):
    return {"started_at": datetime.fromisoformat(start), "wall_end": datetime.fromisoformat(end),
            "active_seconds": active, "setup_id": setup_id, "calibration_id": calibration_id}


def test_period_starts_at_local_midnight():
    # 2026-12-09 05:00 UTC is 10:30 in Kolkata, so "today" is Dec 9 there.
    p = am.period_for(7, KOLKATA, datetime(2026, 12, 9, 5, 0))
    assert p.first_day == date(2026, 12, 3)
    assert p.start == datetime(2026, 12, 2, 18, 30)  # Dec 3 00:00 IST in UTC
    prev = am.previous_period(p)
    assert prev.first_day == date(2026, 11, 26) and prev.end == p.start


def test_event_counts_on_users_local_day_not_utc_day():
    p = am.period_for(2, KOLKATA, datetime(2026, 12, 9, 12, 0))
    # 19:00 UTC on Dec 8 is 00:30 on Dec 9 in Kolkata
    rows = am.timeseries([ev("2026-12-08T19:00:00")], [], p, "day")
    assert [(r["period"], r["alerts"]) for r in rows] == [("2026-12-08", 0), ("2026-12-09", 1)]


def test_empty_buckets_are_present():
    p = am.period_for(7, "UTC", datetime(2026, 12, 9, 12, 0))
    rows = am.timeseries([], [], p, "day")
    assert len(rows) == 7 and all(r["alerts"] == 0 and r["alerts_per_hour"] is None for r in rows)


def test_week_buckets_start_on_monday():
    p = am.period_for(30, "UTC", datetime(2026, 12, 9, 12, 0))  # Wed
    keys = am.bucket_keys(p, "week")
    assert all(k.weekday() == 0 for k in keys)
    assert keys[-1] == date(2026, 12, 7)


def test_session_across_midnight_is_split_between_days():
    p = am.period_for(2, "UTC", datetime(2026, 12, 9, 12, 0))
    # 23:00 -> 01:00 wall time, 3600 active seconds = half an hour per wall hour
    rows = am.timeseries([], [sess("2026-12-08T23:00:00", "2026-12-09T01:00:00", 3600)], p, "day")
    assert [r["monitored_hours"] for r in rows] == [0.5, 0.5]


def test_session_before_period_is_clipped():
    p = am.period_for(1, "UTC", datetime(2026, 12, 9, 12, 0))
    s = sess("2026-12-08T23:00:00", "2026-12-09T01:00:00", 7200)
    assert am.summarize([], [s], p)["monitored_hours"] == 1.0


def test_half_hour_offset_hour_of_day():
    p = am.period_for(1, KOLKATA, datetime(2026, 12, 9, 12, 0))
    # 04:00-05:00 UTC = 09:30-10:30 IST: half in hour 9, half in hour 10
    rows = am.hourly([ev("2026-12-09T04:10:00")], [sess("2026-12-09T04:00:00", "2026-12-09T05:00:00", 3600)], p)
    assert rows[9]["monitored_hours"] == 0.5 and rows[10]["monitored_hours"] == 0.5
    assert rows[9]["alerts"] == 1 and rows[9]["alerts_per_hour"] == 2.0


def test_daylight_saving_day_has_25_hours_and_still_one_bucket():
    # New York leaves DST on 2026-11-01: that local day is 25 hours long.
    p = am.period_for(3, NEW_YORK, datetime(2026, 11, 2, 18, 0))
    keys = am.bucket_keys(p, "day")
    assert [k.isoformat() for k in keys] == ["2026-10-31", "2026-11-01", "2026-11-02"]
    events = [
        ev("2026-11-01T03:30:00"),  # Oct 31 23:30 EDT (UTC-4)
        ev("2026-11-01T04:30:00"),  # Nov 1 00:30 EDT
        ev("2026-11-02T04:30:00"),  # Nov 1 23:30 EST (UTC-5) - still Nov 1 after the change
        ev("2026-11-02T05:30:00"),  # Nov 2 00:30 EST
    ]
    # A session covering the whole local day of Nov 1 (04:00 UTC to 05:00 UTC next day)
    whole_day = sess("2026-11-01T04:00:00", "2026-11-02T05:00:00", 25 * 3600)
    rows = am.timeseries(events, [whole_day], p, "day")
    assert [r["alerts"] for r in rows] == [1, 2, 1]
    assert rows[1]["monitored_hours"] == 25.0


def test_rate_needs_enough_monitoring():
    p = am.period_for(1, "UTC", datetime(2026, 12, 9, 12, 0))
    tiny = sess("2026-12-09T10:00:00", "2026-12-09T10:05:00", 300)  # 5 minutes
    assert am.summarize([ev("2026-12-09T10:01:00")], [tiny], p)["alerts_per_hour"] is None


def test_issue_counts_and_dominant():
    p = am.period_for(1, "UTC", datetime(2026, 12, 9, 12, 0))
    events = [ev("2026-12-09T10:00:00", neck=True), ev("2026-12-09T10:01:00", neck=False, head=True),
              ev("2026-12-09T10:02:00", neck=True, shoulder=True)]
    s = am.summarize(events, [], p)
    assert s["by_issue"] == {"shoulder": 1, "head": 1, "neck": 2}
    assert s["dominant_issue"] == "neck"
    assert am.dominant_issue({"shoulder": 0, "head": 0, "neck": 0}) is None


def test_compare_normalises_by_hours():
    p = am.period_for(7, "UTC", datetime(2026, 12, 9, 12, 0))
    events = [ev("2026-12-09T10:00:00", setup_id=1, calibration_id=10) for _ in range(8)] + \
             [ev("2026-12-09T10:00:00", setup_id=2, calibration_id=20) for _ in range(2)]
    sessions = [sess("2026-12-09T02:00:00", "2026-12-09T10:00:00", 8 * 3600, 1, 10),
                sess("2026-12-09T09:00:00", "2026-12-09T10:00:00", 3600, 2, 20)]
    result = am.compare(events, sessions, p, {1: "Office", 2: "Home"}, {10: (1, 1), 20: (2, 1)})
    rates = {s["name"]: s["alerts_per_hour"] for s in result["setups"]}
    assert rates == {"Office": 1.0, "Home": 2.0}  # more alerts, but the better setup per hour
    assert [v["version"] for v in result["calibration_versions"]] == [1, 1]


@pytest.mark.parametrize("current,previous,expected", [(2.0, 4.0, -50.0), (3.0, None, None), (1.0, 0, None)])
def test_change_percent(current, previous, expected):
    assert am.change_percent(current, previous) == expected
