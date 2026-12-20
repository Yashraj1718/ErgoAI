"""
FastAPI dependencies for authentication.

Every protected router declares `user: CurrentUser = Depends(current_user)`.
Route code then passes user.id into repository functions, which is how
every query gets scoped to the signed-in user.
"""

from fastapi import Request

from app.config import get_settings
from app.db import get_cursor
from app.errors import ApiError
from app.security.sessions import COOKIE_NAME, CurrentUser, resolve_session


def current_user(request: Request) -> CurrentUser:
    token = request.cookies.get(COOKIE_NAME)
    if not token or len(token) > 100:
        raise ApiError(401, "not_authenticated", "Sign in to continue.")

    with get_cursor(commit=True) as cur:  # commit: may refresh last_seen_at
        user = resolve_session(cur, token, get_settings())

    if user is None:
        raise ApiError(401, "not_authenticated", "Your session has ended. Sign in again.")

    request.state.user_id = user.id  # for the access log
    return user


def client_ip(request: Request) -> str:
    # Behind a reverse proxy, run uvicorn with --proxy-headers and
    # --forwarded-allow-ips so request.client is the real client address.
    return request.client.host if request.client else "unknown"
