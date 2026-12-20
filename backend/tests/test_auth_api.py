import pytest

pytest.importorskip("fastapi", reason="install requirements-dev.txt")
pytest.importorskip("pymysql", reason="install requirements-dev.txt")

from tests.conftest import PASSWORD

API = "/api/v1"


def test_register_signs_in_with_httponly_cookie(alice):
    me = alice.get(f"{API}/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"
    assert "password_hash" not in me.json()
    cookie = next(c for c in alice.cookies.jar if c.name == "ergo_session")
    assert cookie.path == "/api"
    assert cookie.has_nonstandard_attr("HttpOnly")


def test_session_token_is_stored_hashed(alice):
    from app.db import get_cursor
    token = alice.cookies.get("ergo_session")
    with get_cursor() as cur:
        cur.execute("SELECT token_hash FROM user_sessions")
        stored = [r["token_hash"] for r in cur.fetchall()]
    assert token.encode() not in stored and len(stored[0]) == 32


def test_password_is_stored_as_argon2id(alice):
    from app.db import get_cursor
    with get_cursor() as cur:
        cur.execute("SELECT password_hash FROM users")
        assert cur.fetchone()["password_hash"].startswith("$argon2id$")


def test_duplicate_email_is_rejected(alice, make_client):
    r = make_client().post(f"{API}/auth/register", json={
        "email": "ALICE@example.com", "password": PASSWORD, "display_name": "A2", "timezone": "UTC"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"


def test_weak_password_reports_field_error(make_client):
    r = make_client().post(f"{API}/auth/register", json={
        "email": "c@example.com", "password": "password1234", "display_name": "C", "timezone": "UTC"})
    assert r.status_code == 422
    assert "common" in r.json()["error"]["fields"]["password"]


def test_unknown_fields_and_bad_timezone_are_rejected(make_client):
    r = make_client().post(f"{API}/auth/register", json={
        "email": "c@example.com", "password": PASSWORD, "display_name": "C", "timezone": "Mars/Base", "admin": True})
    fields = r.json()["error"]["fields"]
    assert r.status_code == 422 and "timezone" in fields and "admin" in fields


def test_login_errors_do_not_reveal_which_emails_exist(alice, make_client):
    wrong_password = make_client().post(f"{API}/auth/login", json={"email": "alice@example.com", "password": "x" * 12})
    unknown_email = make_client().post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "x" * 12})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]


def test_login_is_rate_limited(make_client):
    client = make_client()
    codes = [client.post(f"{API}/auth/login", json={"email": "x@example.com", "password": "y" * 12}).status_code
             for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429


def test_logout_revokes_the_session(alice, make_client):
    token = alice.cookies.get("ergo_session")
    assert alice.post(f"{API}/auth/logout").status_code == 204
    replay = make_client().get(f"{API}/auth/me", headers={"Cookie": f"ergo_session={token}"})
    assert replay.status_code == 401  # the old token no longer works


def test_password_change_signs_out_other_devices(alice, make_client):
    laptop = make_client()
    laptop.post(f"{API}/auth/login", json={"email": "alice@example.com", "password": PASSWORD})
    assert laptop.get(f"{API}/auth/me").status_code == 200

    r = alice.post(f"{API}/auth/password", json={"current_password": PASSWORD,
                                                  "new_password": "a brand new long passphrase"})
    assert r.status_code == 204
    assert laptop.get(f"{API}/auth/me").status_code == 401
    assert alice.get(f"{API}/auth/me").status_code == 200


def test_delete_account_removes_everything(alice):
    from tests.conftest import create_calibrated_setup
    from app.db import get_cursor
    create_calibrated_setup(alice)
    r = alice.request("DELETE", f"{API}/auth/me", json={"password": PASSWORD})
    assert r.status_code == 204
    with get_cursor() as cur:
        for table in ("users", "workstation_setups", "calibration_profiles", "user_sessions"):
            cur.execute(f"SELECT COUNT(*) AS n FROM {table}")
            assert cur.fetchone()["n"] == 0, table


def test_requests_without_session_get_401(make_client):
    r = make_client().get(f"{API}/setups")
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_authenticated"
