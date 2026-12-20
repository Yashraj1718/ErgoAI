"""
Monitoring sessions and posture events.

A session ties a stretch of monitoring to one setup and one calibration
version. Events are always recorded against a session, so the server - not
the browser - decides which user, setup and calibration an event belongs to.

Sessions end in one of two ways:
- stopped: the browser calls /end (or the setup is archived, or the user
  starts monitoring elsewhere);
- timeout: no heartbeat for `timeout` seconds. This is applied lazily:
  whenever we touch a user's sessions, stale ones are closed first. No
  background job is needed.
"""

from app.errors import ApiError, not_found
from app.posture import MIN_SECONDS_BETWEEN_EVENTS
from app.repositories import calibrations as calibrations_repo
from app.repositories import setups as setups_repo


def close_stale_sessions(cur, user_id: int, timeout: int) -> None:
    cur.execute(
        """
        UPDATE monitoring_sessions
        SET ended_at = last_heartbeat_at, end_reason = 'timeout'
        WHERE user_id = %s AND ended_at IS NULL
          AND last_heartbeat_at < UTC_TIMESTAMP(3) - INTERVAL %s SECOND
        """,
        (user_id, timeout),
    )


def end_open_sessions(cur, user_id: int, setup_id: int | None = None) -> None:
    cur.execute(
        """
        UPDATE monitoring_sessions
        SET ended_at = UTC_TIMESTAMP(3), end_reason = 'stopped'
        WHERE user_id = %s AND ended_at IS NULL AND (%s IS NULL OR setup_id = %s)
        """,
        (user_id, setup_id, setup_id),
    )


def start_session(cur, user_id: int, setup_id: int, timeout: int) -> dict:
    setup = setups_repo.get_setup(cur, user_id, setup_id)  # 404 if not the user's
    if setup["archived"]:
        raise ApiError(409, "setup_archived", "This setup is archived. Unarchive it first.")

    calibration = calibrations_repo.get_current(cur, user_id, setup_id)
    if calibration is None:
        raise ApiError(409, "calibration_required", "Calibrate this setup before monitoring.")

    # One active session per user: monitoring in a new tab ends the old one,
    # so the same minutes are never counted twice.
    close_stale_sessions(cur, user_id, timeout)
    end_open_sessions(cur, user_id)

    cur.execute(
        "INSERT INTO monitoring_sessions (user_id, setup_id, calibration_id) VALUES (%s, %s, %s)",
        (user_id, setup_id, calibration["id"]),
    )
    session_id = cur.lastrowid
    cur.execute("SELECT started_at FROM monitoring_sessions WHERE id = %s AND user_id = %s",
                (session_id, user_id))
    started_at = cur.fetchone()["started_at"]

    return {
        "session_id": session_id,
        "setup_id": setup_id,
        "setup_name": setup["name"],
        "started_at": started_at,
        "calibration": calibration,
    }


def _lock_open_session(cur, user_id: int, session_id: int, timeout: int) -> dict:
    """Locks the session row; 404 if not the user's, 409 if it has ended."""
    cur.execute(
        """
        SELECT id, setup_id, calibration_id, ended_at,
               last_heartbeat_at < UTC_TIMESTAMP(3) - INTERVAL %s SECOND AS is_stale
        FROM monitoring_sessions
        WHERE id = %s AND user_id = %s
        FOR UPDATE
        """,
        (timeout, session_id, user_id),
    )
    row = cur.fetchone()
    if row is None:
        raise not_found("session")
    if row["ended_at"] is None and row["is_stale"]:
        cur.execute(
            "UPDATE monitoring_sessions SET ended_at = last_heartbeat_at, end_reason = 'timeout' "
            "WHERE id = %s AND user_id = %s",
            (session_id, user_id),
        )
        row["ended_at"] = True
    if row["ended_at"] is not None:
        raise ApiError(409, "session_ended", "This monitoring session has ended. Start a new one.")
    return row


# Active seconds can only grow, and can never exceed the wall-clock time
# since the session started (+5 s slack). A modified client can't inflate
# monitored time to make its alert rate look better.
_CLAMPED_ACTIVE_SECONDS = """
    GREATEST(active_seconds,
             LEAST(%s, TIMESTAMPDIFF(SECOND, started_at, UTC_TIMESTAMP(3)) + 5))
"""


def heartbeat(cur, user_id: int, session_id: int, active_seconds: int, timeout: int) -> None:
    _lock_open_session(cur, user_id, session_id, timeout)
    cur.execute(
        f"""
        UPDATE monitoring_sessions
        SET last_heartbeat_at = UTC_TIMESTAMP(3), active_seconds = {_CLAMPED_ACTIVE_SECONDS}
        WHERE id = %s AND user_id = %s
        """,
        (active_seconds, session_id, user_id),
    )


def end_session(cur, user_id: int, session_id: int, active_seconds: int | None, timeout: int) -> None:
    """Idempotent: ending an already-ended session is a no-op."""
    try:
        _lock_open_session(cur, user_id, session_id, timeout)
    except ApiError as e:
        if e.code == "session_ended":
            return
        raise
    if active_seconds is None:
        cur.execute(
            "UPDATE monitoring_sessions SET ended_at = UTC_TIMESTAMP(3), last_heartbeat_at = UTC_TIMESTAMP(3), "
            "end_reason = 'stopped' WHERE id = %s AND user_id = %s",
            (session_id, user_id),
        )
    else:
        cur.execute(
            f"""
            UPDATE monitoring_sessions
            SET ended_at = UTC_TIMESTAMP(3), last_heartbeat_at = UTC_TIMESTAMP(3), end_reason = 'stopped',
                active_seconds = {_CLAMPED_ACTIVE_SECONDS}
            WHERE id = %s AND user_id = %s
            """,
            (active_seconds, session_id, user_id),
        )


def record_event(cur, user_id: int, session_id: int, deviations: dict, timeout: int) -> int:
    session = _lock_open_session(cur, user_id, session_id, timeout)

    cur.execute(
        """
        SELECT 1 FROM posture_events
        WHERE session_id = %s AND user_id = %s
          AND occurred_at > UTC_TIMESTAMP(3) - INTERVAL %s SECOND
        LIMIT 1
        """,
        (session_id, user_id, MIN_SECONDS_BETWEEN_EVENTS),
    )
    if cur.fetchone():
        raise ApiError(409, "event_too_soon",
                       "An alert was already recorded for this session in the last few seconds.")

    cur.execute(
        """
        INSERT INTO posture_events
          (user_id, setup_id, calibration_id, session_id,
           shoulder_deviation, head_deviation, neck_deviation)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (user_id, session["setup_id"], session["calibration_id"], session_id,
         round(deviations["shoulder_deviation"], 2), round(deviations["head_deviation"], 2),
         round(deviations["neck_deviation"], 2)),
    )
    event_id = cur.lastrowid  # read before the next execute() replaces it
    # Recording an alert also proves the client is alive.
    cur.execute("UPDATE monitoring_sessions SET last_heartbeat_at = UTC_TIMESTAMP(3) WHERE id = %s AND user_id = %s",
                (session_id, user_id))
    return event_id


def get_event(cur, user_id: int, event_id: int) -> dict:
    cur.execute(_EVENT_SELECT + " WHERE e.user_id = %s AND e.id = %s", (user_id, event_id))
    row = cur.fetchone()
    if row is None:
        raise not_found("event")
    return row


_EVENT_SELECT = """
    SELECT e.id, e.session_id, e.setup_id, s.name AS setup_name, c.version AS calibration_version,
           e.shoulder_deviation, e.head_deviation, e.neck_deviation, e.occurred_at
    FROM posture_events e
    JOIN workstation_setups s ON s.id = e.setup_id AND s.user_id = e.user_id
    JOIN calibration_profiles c ON c.id = e.calibration_id AND c.user_id = e.user_id
"""


def list_events(cur, user_id: int, setup_id: int | None, before_id: int | None,
                limit: int, since=None, until=None) -> list[dict]:
    """Keyset pagination: newest first, `before_id` is the last id of the previous page."""
    cur.execute(
        _EVENT_SELECT + """
        WHERE e.user_id = %s
          AND (%s IS NULL OR e.setup_id = %s)
          AND (%s IS NULL OR e.id < %s)
          AND (%s IS NULL OR e.occurred_at >= %s)
          AND (%s IS NULL OR e.occurred_at < %s)
        ORDER BY e.id DESC
        LIMIT %s
        """,
        (user_id, setup_id, setup_id, before_id, before_id, since, since, until, until, limit),
    )
    return cur.fetchall()


def list_sessions(cur, user_id: int, setup_id: int | None, before_id: int | None, limit: int) -> list[dict]:
    cur.execute(
        """
        SELECT m.id, m.setup_id, s.name AS setup_name, c.version AS calibration_version,
               m.started_at, m.ended_at, m.active_seconds, m.end_reason,
               (SELECT COUNT(*) FROM posture_events e
                 WHERE e.session_id = m.id AND e.user_id = m.user_id) AS alert_count
        FROM monitoring_sessions m
        JOIN workstation_setups s ON s.id = m.setup_id AND s.user_id = m.user_id
        JOIN calibration_profiles c ON c.id = m.calibration_id AND c.user_id = m.user_id
        WHERE m.user_id = %s
          AND (%s IS NULL OR m.setup_id = %s)
          AND (%s IS NULL OR m.id < %s)
        ORDER BY m.id DESC
        LIMIT %s
        """,
        (user_id, setup_id, setup_id, before_id, before_id, limit),
    )
    return cur.fetchall()
