"""
Calibration versions: append-only. There is no update or delete here on
purpose - every past posture event keeps pointing at the exact baseline it
was judged against.
"""

from app.errors import not_found
from app.repositories import setups as setups_repo

_COLUMNS = """
    c.id, c.setup_id, c.version,
    c.shoulder_tilt_baseline AS shoulder_tilt,
    c.head_tilt_baseline AS head_tilt,
    c.neck_inclination_baseline AS neck_inclination,
    c.sample_count, c.created_at,
    r.version AS restored_from_version
"""


def _with_current_flag(rows: list[dict]) -> list[dict]:
    latest = max((r["version"] for r in rows), default=None)
    return [{**r, "is_current": r["version"] == latest} for r in rows]


def list_calibrations(cur, user_id: int, setup_id: int) -> list[dict]:
    setups_repo.get_setup(cur, user_id, setup_id)  # 404 if not the user's
    cur.execute(
        f"""
        SELECT {_COLUMNS}
        FROM calibration_profiles c
        LEFT JOIN calibration_profiles r ON r.id = c.restored_from_id AND r.user_id = c.user_id
        WHERE c.user_id = %s AND c.setup_id = %s
        ORDER BY c.version DESC
        """,
        (user_id, setup_id),
    )
    return _with_current_flag(cur.fetchall())


def get_current(cur, user_id: int, setup_id: int) -> dict | None:
    cur.execute(
        f"""
        SELECT {_COLUMNS}
        FROM calibration_profiles c
        LEFT JOIN calibration_profiles r ON r.id = c.restored_from_id AND r.user_id = c.user_id
        WHERE c.user_id = %s AND c.setup_id = %s
        ORDER BY c.version DESC LIMIT 1
        """,
        (user_id, setup_id),
    )
    row = cur.fetchone()
    return {**row, "is_current": True} if row else None


def get_calibration(cur, user_id: int, setup_id: int, calibration_id: int) -> dict:
    cur.execute(
        """
        SELECT id, shoulder_tilt_baseline, head_tilt_baseline, neck_inclination_baseline, sample_count
        FROM calibration_profiles WHERE id = %s AND setup_id = %s AND user_id = %s
        """,
        (calibration_id, setup_id, user_id),
    )
    row = cur.fetchone()
    if row is None:
        raise not_found("calibration")
    return row


def create_version(cur, user_id: int, setup_id: int, shoulder_tilt: float, head_tilt: float,
                   neck_inclination: float, sample_count: int,
                   restored_from_id: int | None = None) -> dict:
    """
    Inserts version n+1. Must run inside a transaction (get_cursor(commit=True)).

    The setup row is locked first, so two simultaneous recalibrations of the
    same setup run one after the other and get versions n+1 and n+2 instead
    of both computing n+1. The UNIQUE (setup_id, version) key is the backstop.
    """
    setup = setups_repo.lock_setup(cur, user_id, setup_id)
    setups_repo.require_active(setup)

    cur.execute(
        "SELECT COALESCE(MAX(version), 0) + 1 AS next_version FROM calibration_profiles "
        "WHERE setup_id = %s AND user_id = %s",
        (setup_id, user_id),
    )
    version = cur.fetchone()["next_version"]

    cur.execute(
        """
        INSERT INTO calibration_profiles
          (user_id, setup_id, version, shoulder_tilt_baseline, head_tilt_baseline,
           neck_inclination_baseline, sample_count, restored_from_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (user_id, setup_id, version, round(shoulder_tilt, 4), round(head_tilt, 4),
         round(neck_inclination, 4), sample_count, restored_from_id),
    )
    current = get_current(cur, user_id, setup_id)
    if current is None:  # cannot happen inside the same transaction
        raise not_found("calibration")
    return current


def restore_version(cur, user_id: int, setup_id: int, calibration_id: int) -> dict:
    old = get_calibration(cur, user_id, setup_id, calibration_id)
    return create_version(
        cur, user_id, setup_id,
        float(old["shoulder_tilt_baseline"]), float(old["head_tilt_baseline"]),
        float(old["neck_inclination_baseline"]), old["sample_count"],
        restored_from_id=old["id"],
    )
