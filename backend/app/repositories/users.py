"""
User queries. These are the only repository functions not keyed by an
authenticated user_id, because they run before anyone is signed in
(register, login). Everything after that is scoped by user_id.
"""

USER_COLUMNS = "id, email, display_name, timezone, created_at"


def find_by_email(cur, email: str) -> dict | None:
    cur.execute(
        f"SELECT {USER_COLUMNS}, password_hash, is_active FROM users WHERE email = %s",
        (email,),
    )
    return cur.fetchone()


def create_user(cur, email: str, password_hash: str, display_name: str, timezone: str) -> int:
    cur.execute(
        "INSERT INTO users (email, password_hash, display_name, timezone) VALUES (%s, %s, %s, %s)",
        (email, password_hash, display_name, timezone),
    )
    return cur.lastrowid


def get_user(cur, user_id: int) -> dict | None:
    cur.execute(f"SELECT {USER_COLUMNS} FROM users WHERE id = %s", (user_id,))
    return cur.fetchone()


def get_password_hash(cur, user_id: int) -> str | None:
    cur.execute("SELECT password_hash FROM users WHERE id = %s", (user_id,))
    row = cur.fetchone()
    return row["password_hash"] if row else None


def record_login(cur, user_id: int, new_hash: str | None) -> None:
    if new_hash:
        cur.execute("UPDATE users SET last_login_at = UTC_TIMESTAMP(3), password_hash = %s WHERE id = %s",
                    (new_hash, user_id))
    else:
        cur.execute("UPDATE users SET last_login_at = UTC_TIMESTAMP(3) WHERE id = %s", (user_id,))


def update_profile(cur, user_id: int, display_name: str | None, timezone: str | None) -> None:
    cur.execute(
        """
        UPDATE users
        SET display_name = COALESCE(%s, display_name),
            timezone = COALESCE(%s, timezone)
        WHERE id = %s
        """,
        (display_name, timezone, user_id),
    )


def set_password_hash(cur, user_id: int, password_hash: str) -> None:
    cur.execute("UPDATE users SET password_hash = %s WHERE id = %s", (password_hash, user_id))


def delete_user(cur, user_id: int) -> None:
    # ON DELETE CASCADE removes sessions, setups, calibrations, monitoring
    # sessions, events, tips and conversations.
    cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
