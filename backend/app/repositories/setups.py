"""
Workstation setup queries. Every function takes user_id and every WHERE
clause includes it: a setup id belonging to someone else behaves exactly
like an id that doesn't exist.
"""

from app.errors import ApiError, not_found

# Latest calibration per setup is found with a correlated subquery:
# "the calibration row whose version is the highest for this setup".
_SETUP_SELECT = """
    SELECT s.id, s.name, s.description, s.archived_at, s.created_at,
           c.id AS calibration_id, c.version AS calibration_version,
           c.created_at AS calibration_created_at,
           (SELECT MAX(m.started_at) FROM monitoring_sessions m
             WHERE m.setup_id = s.id AND m.user_id = s.user_id) AS last_monitored_at
    FROM workstation_setups s
    LEFT JOIN calibration_profiles c
      ON c.id = (SELECT c2.id FROM calibration_profiles c2
                  WHERE c2.setup_id = s.id AND c2.user_id = s.user_id
                  ORDER BY c2.version DESC LIMIT 1)
"""


def _to_out(row: dict) -> dict:
    current = None
    if row["calibration_id"] is not None:
        current = {"id": row["calibration_id"], "version": row["calibration_version"],
                   "created_at": row["calibration_created_at"]}
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "archived": row["archived_at"] is not None,
        "created_at": row["created_at"],
        "current_calibration": current,
        "last_monitored_at": row["last_monitored_at"],
    }


def list_setups(cur, user_id: int, include_archived: bool) -> list[dict]:
    cur.execute(
        _SETUP_SELECT + """
        WHERE s.user_id = %s AND (%s OR s.archived_at IS NULL)
        ORDER BY s.archived_at IS NOT NULL, s.name
        """,
        (user_id, include_archived),
    )
    return [_to_out(r) for r in cur.fetchall()]


def get_setup(cur, user_id: int, setup_id: int) -> dict:
    cur.execute(_SETUP_SELECT + " WHERE s.user_id = %s AND s.id = %s", (user_id, setup_id))
    row = cur.fetchone()
    if row is None:
        raise not_found("setup")
    return _to_out(row)


def lock_setup(cur, user_id: int, setup_id: int) -> dict:
    """
    Locks the setup row until the transaction ends (SELECT ... FOR UPDATE).
    Concurrent transactions that lock the same setup wait their turn, which
    serialises calibration version numbering for that setup.
    """
    cur.execute(
        "SELECT id, archived_at FROM workstation_setups WHERE id = %s AND user_id = %s FOR UPDATE",
        (setup_id, user_id),
    )
    row = cur.fetchone()
    if row is None:
        raise not_found("setup")
    return row


def require_active(setup_row: dict) -> None:
    if setup_row["archived_at"] is not None:
        raise ApiError(409, "setup_archived", "This setup is archived. Unarchive it first.")


def create_setup(cur, user_id: int, name: str, description: str | None) -> int:
    cur.execute(
        "INSERT INTO workstation_setups (user_id, name, description) VALUES (%s, %s, %s)",
        (user_id, name, description),
    )
    return cur.lastrowid


def update_setup(cur, user_id: int, setup_id: int, fields: dict) -> None:
    # Only whitelisted column names reach the SQL text; values stay parameterised.
    allowed = {"name", "description"}
    columns = [c for c in fields if c in allowed]
    if not columns:
        return
    assignments = ", ".join(f"{c} = %s" for c in columns)
    cur.execute(
        f"UPDATE workstation_setups SET {assignments} WHERE id = %s AND user_id = %s",
        (*[fields[c] for c in columns], setup_id, user_id),
    )


def set_archived(cur, user_id: int, setup_id: int, archived: bool) -> None:
    cur.execute(
        "UPDATE workstation_setups SET archived_at = IF(%s, COALESCE(archived_at, UTC_TIMESTAMP(3)), NULL) "
        "WHERE id = %s AND user_id = %s",
        (archived, setup_id, user_id),
    )
    if cur.rowcount == 0:
        # rowcount is 0 both for "not yours" and "no change"; check which.
        cur.execute("SELECT 1 FROM workstation_setups WHERE id = %s AND user_id = %s", (setup_id, user_id))
        if cur.fetchone() is None:
            raise not_found("setup")


def owned_setup_ids(cur, user_id: int, setup_ids: list[int]) -> set[int]:
    if not setup_ids:
        return set()
    placeholders = ", ".join(["%s"] * len(setup_ids))
    cur.execute(
        f"SELECT id FROM workstation_setups WHERE user_id = %s AND id IN ({placeholders})",
        (user_id, *setup_ids),
    )
    return {r["id"] for r in cur.fetchall()}
