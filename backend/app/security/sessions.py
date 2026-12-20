"""
Server-side sessions.

The browser holds a random 256-bit token in an httpOnly cookie. The
database stores only SHA-256(token), so a leaked database backup cannot be
replayed as live sessions. A plain (unsalted) SHA-256 is enough here
because the token is random and long - unlike passwords, it cannot be
guessed from a dictionary.
"""

import hashlib
import secrets
from dataclasses import dataclass

from fastapi import Response

from app.config import Settings

COOKIE_NAME = "ergo_session"
COOKIE_PATH = "/api"
TOUCH_AFTER_SECONDS = 300  # update last_seen_at at most every 5 minutes


@dataclass(frozen=True)
class CurrentUser:
    id: int
    email: str
    display_name: str
    timezone: str
    session_id: int


def new_token() -> str:
    return secrets.token_urlsafe(32)  # 32 random bytes, ~43 URL-safe chars


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def create_session(cur, user_id: int, user_agent: str | None, settings: Settings) -> str:
    token = new_token()
    cur.execute(
        """
        INSERT INTO user_sessions (user_id, token_hash, expires_at, user_agent)
        VALUES (%s, %s, UTC_TIMESTAMP(3) + INTERVAL %s DAY, %s)
        """,
        (user_id, hash_token(token), settings.session_absolute_days, (user_agent or "")[:255] or None),
    )
    return token


def resolve_session(cur, token: str, settings: Settings) -> CurrentUser | None:
    """Returns the signed-in user for a cookie token, or None if invalid."""
    cur.execute(
        """
        SELECT s.id AS session_id,
               TIMESTAMPDIFF(SECOND, s.last_seen_at, UTC_TIMESTAMP(3)) AS idle_seconds,
               u.id, u.email, u.display_name, u.timezone
        FROM user_sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = %s
          AND s.revoked_at IS NULL
          AND s.expires_at > UTC_TIMESTAMP(3)
          AND s.last_seen_at > UTC_TIMESTAMP(3) - INTERVAL %s DAY
          AND u.is_active = TRUE
        """,
        (hash_token(token), settings.session_idle_days),
    )
    row = cur.fetchone()
    if row is None:
        return None

    if row["idle_seconds"] >= TOUCH_AFTER_SECONDS:
        cur.execute("UPDATE user_sessions SET last_seen_at = UTC_TIMESTAMP(3) WHERE id = %s AND user_id = %s",
                    (row["session_id"], row["id"]))

    return CurrentUser(id=row["id"], email=row["email"], display_name=row["display_name"],
                       timezone=row["timezone"], session_id=row["session_id"])


def revoke_session(cur, session_id: int, user_id: int) -> None:
    cur.execute(
        "UPDATE user_sessions SET revoked_at = UTC_TIMESTAMP(3) "
        "WHERE id = %s AND user_id = %s AND revoked_at IS NULL",
        (session_id, user_id),
    )


def revoke_other_sessions(cur, user_id: int, keep_session_id: int | None) -> int:
    cur.execute(
        "UPDATE user_sessions SET revoked_at = UTC_TIMESTAMP(3) "
        "WHERE user_id = %s AND revoked_at IS NULL AND id <> %s",
        (user_id, keep_session_id or 0),
    )
    return cur.rowcount


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.session_absolute_days * 86400,
        path=COOKIE_PATH,
        httponly=True,          # JavaScript cannot read it (limits XSS damage)
        secure=settings.cookie_secure,  # HTTPS only outside development
        samesite="lax",         # not sent on cross-site POST/fetch
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, httponly=True,
                           secure=settings.cookie_secure, samesite="lax")
