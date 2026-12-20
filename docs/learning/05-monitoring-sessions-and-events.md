# Feature 5 — Monitoring sessions and events

## 1. Why

The old app posted an alert with whatever `calibration_id` the script sent,
and nobody knew how long monitoring had run. Two problems for a multi-user
web app:

1. **Trust.** A browser can send anything. The server must decide which user,
   setup and calibration an alert belongs to.
2. **Fair comparison.** A setup used 8 hours a day will always have more alerts
   than one used for 1 hour. We need alerts per monitored hour, so we need the
   monitored hours.

## 2. Flow

```
Start  POST /monitoring/sessions {"setup_id": 7}
       → server picks setup 7's current calibration, ends any other open session,
         returns {session_id, calibration baseline, heartbeat_interval_seconds: 60}
Loop   browser compares each frame against the baseline (feature 1 code)
       every 60 s: POST /sessions/{id}/heartbeat {"active_seconds": 1830}
       on alert:   POST /sessions/{id}/events {"neck_deviation": 17.4}
Stop   POST /sessions/{id}/end {"active_seconds": 1912}
Crash  no heartbeat for 5 min → treated as ended at its last heartbeat ("timeout")
```

## 3. Files

| File | Purpose |
| --- | --- |
| `app/posture.py` | Thresholds (8°, 8°, 15°) and the 9-second minimum event spacing; a test checks they match the shared fixtures |
| `app/schemas/monitoring.py` | `EventCreate` validates each deviation is 0 or beyond its threshold; `Page[T]` for pagination |
| `app/repositories/monitoring.py` | Session lifecycle, lazy timeouts, events, history lists |
| `app/routers/monitoring.py` | `/monitoring/sessions...` and `/events` |

## 4. Key ideas

**Server-derived fields.** An event body has only three deviations. The
server takes the user from the cookie, and the setup and calibration from the
session row, which also checks ownership. The timestamp comes from the
server clock. A modified client can't file an alert under another setup or a
fake date.

**Plausibility checks.** An alert needs 10 s of continuous bad posture, so two
genuine alerts in one session are ≥ 10 s apart. The server rejects a second
one within 9 s (`409 event_too_soon`). Heartbeat time is clamped:

```sql
active_seconds = GREATEST(active_seconds,
                 LEAST(%s, TIMESTAMPDIFF(SECOND, started_at, UTC_TIMESTAMP(3)) + 5))
```

It can only grow, and never beyond the real time since the session started.

**Lazy expiration.** No background job is needed: whenever a user's sessions
are touched (start, heartbeat, event), stale ones are closed first. Simple,
with no scheduler to run, and correct for analytics because monitored time
comes from the reported active seconds.

**One active session per user.** Starting monitoring ends the previous
session, so two tabs never double-count time.

**Keyset pagination.** `/events?cursor=123` returns events with `id < 123`,
newest first, fetching `limit + 1` rows to know whether there's a next page.
Unlike `OFFSET`, it stays fast deep into history and doesn't skip or repeat
rows when new events arrive.

## 5. API

```
POST /api/v1/monitoring/sessions {"setup_id": 7}
→ 201 {"session_id": 88, "setup_name": "Home office", "started_at": "...Z",
       "calibration": {"id": 42, "version": 2, "shoulder_tilt": 0.53, "head_tilt": -1.97, "neck_inclination": -0.35},
       "heartbeat_interval_seconds": 60, "timeout_seconds": 300}
   409 calibration_required | 409 setup_archived | 404 setup_not_found

POST /api/v1/monitoring/sessions/88/events {"neck_deviation": 17.4}
→ 201 {"id": 901, "setup_name": "Home office", "calibration_version": 2, "neck_deviation": 17.4, ...}
   422 if all zero or e.g. neck 10 (under 15°) | 409 event_too_soon | 409 session_ended

GET /api/v1/events?setup_id=7&limit=50&cursor=901 → {"items": [...], "next_cursor": 851}
```

## 6. SQL

```sql
-- Lock the session and learn whether it went stale, in one statement
SELECT id, setup_id, calibration_id, ended_at,
       last_heartbeat_at < UTC_TIMESTAMP(3) - INTERVAL %s SECOND AS is_stale
FROM monitoring_sessions WHERE id = %s AND user_id = %s FOR UPDATE;
```

The composite foreign key `posture_events(session_id, user_id, setup_id,
calibration_id) → monitoring_sessions(...)` guarantees an event's setup and
calibration match its session's.

## 7. Security

- Never trust client-computed context: derive it on the server.
- Bounds and plausibility checks on every number.
- `FOR UPDATE` on the session row serialises heartbeats and events for that
  session, avoiding lost updates.

## 8. Alternatives

| Option | Trade-off |
| --- | --- |
| WebSocket streaming every frame's result | Real-time dashboards, but far more traffic, and it sends per-frame posture data the server doesn't need |
| Cron job for timeouts | Fine, but one more moving part; lazy expiry needs none |
| `OFFSET` pagination | Simpler; slow on deep pages and unstable while data is inserted |
| Client-sent timestamps | Allow offline buffering, but clocks lie; would need clamping |

## 9. Interview questions

**Q: Why not trust data from the frontend?** Anyone can call the API directly
or modify the JS. Validate, bound and derive on the server.

**Q: Offset vs cursor (keyset) pagination?** OFFSET scans and discards rows, so
it gets slower with depth and shifts when rows are inserted. Keyset uses an
indexed `WHERE id < last_seen` and stays O(page size).

**Q: How do you detect a client that disappeared?** Heartbeats plus a timeout,
expired lazily or by a scheduled job.

**Q: What does `SELECT ... FOR UPDATE` do?** It locks the selected rows until
the transaction ends, so concurrent writers to those rows queue.

**Q: Idempotency: why is `/end` idempotent?** Networks retry. Calling it twice
should produce the same result, not an error.
