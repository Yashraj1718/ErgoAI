"""
Test setup.

Pure tests (test_static.py, test_analytics_math.py) run anywhere.
API tests need MySQL and the packages in requirements-dev.txt. They use a
separate database named by TEST_DB_NAME (default ergoai_test), which is
DROPPED and recreated at the start of every run, and are skipped with a
message if MySQL can't be reached.
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parent.parent

# Configure the environment BEFORE the app is imported anywhere.
load_dotenv(BACKEND / ".env")
os.environ["DB_NAME"] = os.environ.get("TEST_DB_NAME", "ergoai_test")
os.environ["APP_ENV"] = "development"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:5173"
os.environ["GEMINI_API_KEY"] = ""  # AI tests patch the client explicitly

ORIGIN = {"Origin": "http://localhost:5173"}
PASSWORD = "correct horse battery staple"


@pytest.fixture(scope="session")
def database():
    try:
        import pymysql  # noqa: F401
        from app.db import get_connection
        from app.migrations import apply_migrations
        from app.config import get_settings
        name = get_settings().db_name
        if not name.endswith("_test"):
            pytest.exit(f"Refusing to run API tests against '{name}': TEST_DB_NAME must end with _test.")
        admin = get_connection(database="mysql")
    except Exception as e:  # missing packages or MySQL not running
        pytest.skip(f"MySQL not available for API tests: {e}")

    with admin.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS `{name}`")
        cur.execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
    admin.commit()
    admin.close()

    conn = get_connection()
    apply_migrations(conn, log=lambda *_: None)
    conn.close()
    return name


@pytest.fixture
def app(database):
    from app.db import get_cursor
    from app.main import app as fastapi_app
    from app.security.rate_limit import limiter

    limiter.clear()
    with get_cursor(commit=True) as cur:
        cur.execute("DELETE FROM users")  # cascades to every other table
    return fastapi_app


@pytest.fixture
def make_client(app):
    from fastapi.testclient import TestClient

    def _make() -> TestClient:
        client = TestClient(app, base_url="http://testserver")
        client.headers.update(ORIGIN)
        return client

    return _make


@pytest.fixture
def register(make_client):
    """Creates a user and returns a client signed in as them."""
    def _register(email: str, name: str = "Test User", timezone: str = "Asia/Kolkata"):
        client = make_client()
        r = client.post("/api/v1/auth/register", json={
            "email": email, "password": PASSWORD, "display_name": name, "timezone": timezone})
        assert r.status_code == 201, r.text
        client.user = r.json()
        return client

    return _register


@pytest.fixture
def alice(register):
    return register("alice@example.com", "Alice")


@pytest.fixture
def bob(register):
    return register("bob@example.com", "Bob")


BASELINE = {"shoulder_tilt": 0.5, "head_tilt": -2.0, "neck_inclination": 1.25, "sample_count": 150}


def create_calibrated_setup(client, name="Office desk"):
    setup = client.post("/api/v1/setups", json={"name": name}).json()
    calibration = client.post(f"/api/v1/setups/{setup['id']}/calibrations", json=BASELINE)
    assert calibration.status_code == 201, calibration.text
    return setup["id"]
