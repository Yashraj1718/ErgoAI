from fastapi import APIRouter, Depends, Request, Response, status

from app.config import get_settings
from app.db import get_cursor, is_duplicate_key
from app.errors import ApiError
from app.repositories import users as users_repo
from app.schemas.auth import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserOut,
)
from app.security import sessions
from app.security.deps import client_ip, current_user
from app.security.password_policy import password_problems
from app.security.passwords import hash_password, verify_password
from app.security.rate_limit import enforce
from app.security.sessions import CurrentUser

router = APIRouter(prefix="/auth", tags=["auth"])


def _invalid_login() -> ApiError:
    # One message for "no such email" and "wrong password", so the login
    # form can't be used to discover which emails have accounts.
    return ApiError(401, "invalid_credentials", "That email and password don't match an account.")


def _password_error(field: str, problems: list[str]) -> ApiError:
    return ApiError(422, "validation_failed", "Some fields need attention.", {field: " ".join(problems)})


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request, response: Response):
    enforce("register_ip", client_ip(request))

    problems = password_problems(body.password, body.email, body.display_name)
    if problems:
        raise _password_error("password", problems)

    settings = get_settings()
    password_hash = hash_password(body.password)  # slow on purpose; outside the transaction
    try:
        with get_cursor(commit=True) as cur:
            user_id = users_repo.create_user(cur, body.email, password_hash, body.display_name, body.timezone)
            token = sessions.create_session(cur, user_id, request.headers.get("user-agent"), settings)
            user = users_repo.get_user(cur, user_id)
    except Exception as e:
        if is_duplicate_key(e):
            # Saying "already registered" reveals that the email has an
            # account. The trade-off is accepted for usability; the
            # registration rate limit keeps bulk probing slow.
            raise ApiError(409, "email_taken", "An account with this email already exists. Sign in instead.",
                           {"email": "This email is already registered."}) from e
        raise

    sessions.set_session_cookie(response, token, settings)
    return user


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response):
    enforce("login_ip", client_ip(request))
    enforce("login_email", body.email)

    settings = get_settings()
    with get_cursor() as cur:
        row = users_repo.find_by_email(cur, body.email)

    stored_hash = row["password_hash"] if row and row["is_active"] else None
    ok, new_hash = verify_password(stored_hash, body.password)  # same cost either way
    if not ok:
        raise _invalid_login()

    with get_cursor(commit=True) as cur:
        users_repo.record_login(cur, row["id"], new_hash)
        token = sessions.create_session(cur, row["id"], request.headers.get("user-agent"), settings)

    sessions.set_session_cookie(response, token, settings)
    return {k: v for k, v in row.items() if k not in ("password_hash", "is_active")}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        sessions.revoke_session(cur, user.session_id, user.id)
    sessions.clear_session_cookie(response, get_settings())


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        return users_repo.get_user(cur, user.id)


@router.patch("/me", response_model=UserOut)
def update_me(body: UpdateProfileRequest, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        users_repo.update_profile(cur, user.id, body.display_name, body.timezone)
        return users_repo.get_user(cur, user.id)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: ChangePasswordRequest, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        stored = users_repo.get_password_hash(cur, user.id)
    ok, _ = verify_password(stored, body.current_password)
    if not ok:
        raise ApiError(422, "validation_failed", "Some fields need attention.",
                       {"current_password": "Your current password is incorrect."})

    problems = password_problems(body.new_password, user.email, user.display_name)
    if problems:
        raise _password_error("new_password", problems)

    new_hash = hash_password(body.new_password)
    with get_cursor(commit=True) as cur:
        users_repo.set_password_hash(cur, user.id, new_hash)
        # Anyone holding an old session (maybe the reason for the change) is signed out.
        sessions.revoke_other_sessions(cur, user.id, keep_session_id=user.session_id)


@router.post("/sessions/revoke-others")
def revoke_others(user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        count = sessions.revoke_other_sessions(cur, user.id, keep_session_id=user.session_id)
    return {"revoked": count}


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(body: DeleteAccountRequest, response: Response, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        stored = users_repo.get_password_hash(cur, user.id)
    ok, _ = verify_password(stored, body.password)
    if not ok:
        raise ApiError(422, "validation_failed", "Some fields need attention.",
                       {"password": "Your password is incorrect."})

    with get_cursor(commit=True) as cur:
        users_repo.delete_user(cur, user.id)
    sessions.clear_session_cookie(response, get_settings())
