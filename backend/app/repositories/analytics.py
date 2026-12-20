"""
Analytics reads. Each query is filtered by user_id first, then by an
indexed time range: ix_events_user_time (user_id, occurred_at) and
ix_msess_user_time (user_id, started_at) let MySQL jump straight to one
user's rows for the period instead of scanning the table.
"""


def _setup_filter(setup_ids: list[int] | None, column: str) -> tuple[str, tuple]:
    if not setup_ids:
        return "", ()
    placeholders = ", ".join(["%s"] * len(setup_ids))
    return f" AND {column} IN ({placeholders})", tuple(setup_ids)


def fetch_events(cur, user_id: int, start, end, setup_ids: list[int] | None = None) -> list[dict]:
    clause, params = _setup_filter(setup_ids, "setup_id")
    cur.execute(
        f"""
        SELECT occurred_at, setup_id, calibration_id,
               shoulder_deviation <> 0 AS shoulder,
               head_deviation <> 0 AS head,
               neck_deviation <> 0 AS neck
        FROM posture_events
        WHERE user_id = %s AND occurred_at >= %s AND occurred_at < %s{clause}
        """,
        (user_id, start, end, *params),
    )
    return cur.fetchall()


def fetch_sessions(cur, user_id: int, start, end, setup_ids: list[int] | None = None) -> list[dict]:
    """Sessions overlapping [start, end): started before the end, still running or ended after the start."""
    clause, params = _setup_filter(setup_ids, "setup_id")
    cur.execute(
        f"""
        SELECT setup_id, calibration_id, started_at, active_seconds,
               COALESCE(ended_at, last_heartbeat_at) AS wall_end
        FROM monitoring_sessions
        WHERE user_id = %s
          AND started_at < %s
          AND COALESCE(ended_at, last_heartbeat_at) >= %s{clause}
        """,
        (user_id, end, start, *params),
    )
    return cur.fetchall()


def setup_names(cur, user_id: int, setup_ids: list[int] | None = None) -> dict[int, str]:
    clause, params = _setup_filter(setup_ids, "id")
    cur.execute(f"SELECT id, name FROM workstation_setups WHERE user_id = %s{clause} ORDER BY name",
                (user_id, *params))
    return {r["id"]: r["name"] for r in cur.fetchall()}


def calibration_versions(cur, user_id: int, setup_ids: list[int]) -> dict[int, tuple[int, int]]:
    clause, params = _setup_filter(setup_ids, "setup_id")
    cur.execute(f"SELECT id, setup_id, version FROM calibration_profiles WHERE user_id = %s{clause}",
                (user_id, *params))
    return {r["id"]: (r["setup_id"], r["version"]) for r in cur.fetchall()}
