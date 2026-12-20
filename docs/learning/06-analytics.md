# Feature 6 — Analytics

## 1. Why

Users want three answers: how am I doing overall, how is each desk doing,
and which desk is better. Raw alert counts mislead, because more monitoring
means more alerts. Every view therefore reports **alerts per monitored hour**,
in the user's own calendar days.

## 2. Flow

```
GET /analytics/timeseries?days=30&bucket=day[&setup_id=7]
  1. period = last 30 local days in the user's time zone → UTC start/end
  2. SQL: this user's events and overlapping sessions in [start, end)  (indexed)
  3. Python (analytics_math): convert to local time, bucket, spread session
     time over the buckets, compute rates, fill empty buckets with zeros
  4. JSON points for Recharts
```

## 3. Files

| File | Purpose |
| --- | --- |
| `app/services/analytics_math.py` | Pure calculations: periods, buckets, session slicing, summaries, comparison. No DB, fully unit-tested |
| `app/repositories/analytics.py` | Four small queries, each `user_id` first plus a time range |
| `app/services/analytics.py` | Use cases combining the two; also used by the AI features |
| `app/routers/analytics.py` | `/summary`, `/timeseries`, `/breakdown`, `/hourly`, `/compare` |
| `tests/test_analytics_math.py` | 14 tests incl. half-hour offsets (India) and a daylight-saving day |

## 4. Key ideas

**Why not `GROUP BY DATE(occurred_at)` in SQL?** That groups by UTC days. An
alert at 00:30 in India is 19:00 the previous day in UTC. MySQL can convert
time zones only if its zone tables are loaded, and Windows installs don't have
them. So SQL filters (fast, indexed) and Python groups with `zoneinfo`, which
knows every zone's rules, including daylight-saving days that are 23 or 25
hours long.

**Session slicing.** A 9 pm–1 am session's active time is spread evenly over
its span in 15-minute UTC slices, then each slice is assigned to its local
day or hour. Every real UTC offset is a multiple of 15 minutes, so a slice
never straddles a local hour boundary. Sessions crossing midnight count toward
both days, and sessions that started before the period count only for the part
inside it.

**Rates need enough data.** `alerts_per_hour` is `null` under 6 minutes of
monitoring, so one alert in 2 minutes doesn't show as "30 per hour".

**Comparison is per hour, and per calibration version.** `/compare` returns
each setup's rate plus a row per calibration version, so you can see whether
recalibrating a desk improved its numbers.

**Period definition.** "Last 7 days" = today plus the previous 6 full local
days. `previous` covers the 7 days before that, for the "change vs previous"
figure.

## 5. API

```
GET /api/v1/analytics/summary?days=7
→ {"days": 7, "alerts": 23, "monitored_hours": 11.5, "alerts_per_hour": 2.0,
   "by_issue": {"shoulder": 4, "head": 6, "neck": 15}, "dominant_issue": "neck",
   "previous": {"alerts": 30, "monitored_hours": 10.0, "alerts_per_hour": 3.0},
   "alerts_per_hour_change_percent": -33.3}

GET /api/v1/analytics/compare?setup_ids=7,9&days=30
→ {"setups": [{"setup_id": 7, "name": "Home office", "alerts_per_hour": 1.4, ...}, ...],
   "calibration_versions": [{"name": "Home office", "version": 1, "alerts_per_hour": 2.1}, ...],
   "trends": [{"setup_id": 7, "points": [...]}, ...], "bucket": "day"}
```

`days` must be 7, 30, 90 or 365. A full year can't use day buckets.

## 6. SQL

```sql
SELECT occurred_at, setup_id, calibration_id,
       shoulder_deviation <> 0 AS shoulder, head_deviation <> 0 AS head, neck_deviation <> 0 AS neck
FROM posture_events
WHERE user_id = %s AND occurred_at >= %s AND occurred_at < %s;   -- uses ix_events_user_time

-- sessions OVERLAPPING the range (not just starting in it)
WHERE user_id = %s AND started_at < %s AND COALESCE(ended_at, last_heartbeat_at) >= %s
```

The overlap test (`start < range_end AND end >= range_start`) is a classic:
two intervals overlap exactly when each starts before the other ends.

## 7. Security

- Every query is scoped by `user_id`; `setup_id` filters are ownership-checked first.
- `/compare` verifies all ids belong to the caller and returns 404 otherwise,
  so a mixed list can't reveal whether a foreign id exists.
- Inputs are whitelisted (`days`, `bucket`) and never enter SQL as text.

## 8. Alternatives

| Option | Trade-off |
| --- | --- |
| SQL `CONVERT_TZ` + `GROUP BY` | Less data transferred; needs MySQL zone tables, and DST handling inside SQL is harder to test |
| Fixed UTC offset per user | Breaks on daylight-saving days |
| Pre-aggregated daily table (materialised) | Faster at large scale; adds write-time complexity and stale-data risk. Worth it at millions of rows, not here |
| Counting sessions by start time only | Misattributes long or overnight sessions |

## 9. Interview questions

**Q: How would you show per-day stats for users in different time zones?**
Store UTC; convert to the user's IANA zone at query or aggregation time; define
"day" as local midnight to midnight.

**Q: Why normalise by time?** Raw counts confound exposure. Rates (per hour)
make periods and setups comparable.

**Q: When would you pre-aggregate?** When reads dominate and raw scans get slow:
keep a daily summary table updated on write or by a job, and accept slight lag.

**Q: How do you test time-dependent code?** Inject "now", use fixed dates, and
cover edge cases: midnight, DST transitions, half-hour offsets.

**Q: Composite index `(user_id, occurred_at)`: why that order?** Equality column
first, range column second, so the index narrows to one user, then scans only
their time range.
