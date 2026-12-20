"""
Authorization tests: Bob must not be able to read, change or even detect
any of Alice's resources. Every id-taking route must answer 404.
"""

import pytest

pytest.importorskip("fastapi", reason="install requirements-dev.txt")
pytest.importorskip("pymysql", reason="install requirements-dev.txt")

from tests.conftest import BASELINE, create_calibrated_setup

API = "/api/v1"


@pytest.fixture
def alices_data(alice):
    setup_id = create_calibrated_setup(alice)
    calibration_id = alice.get(f"{API}/setups/{setup_id}/calibrations/current").json()["id"]
    session_id = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).json()["session_id"]
    alice.post(f"{API}/monitoring/sessions/{session_id}/events", json={"neck_deviation": 20})
    conversation_id = alice.post(f"{API}/assistant/conversations").json()["id"]
    return {"setup": setup_id, "calibration": calibration_id, "session": session_id,
            "conversation": conversation_id}


def test_bob_gets_404_for_every_alice_resource(alices_data, bob):
    d = alices_data
    attempts = [
        ("GET", f"/setups/{d['setup']}", None),
        ("PATCH", f"/setups/{d['setup']}", {"name": "mine now"}),
        ("POST", f"/setups/{d['setup']}/archive", None),
        ("GET", f"/setups/{d['setup']}/calibrations", None),
        ("GET", f"/setups/{d['setup']}/calibrations/current", None),
        ("POST", f"/setups/{d['setup']}/calibrations", BASELINE),
        ("POST", f"/setups/{d['setup']}/calibrations/{d['calibration']}/restore", None),
        ("POST", "/monitoring/sessions", {"setup_id": d["setup"]}),
        ("POST", f"/monitoring/sessions/{d['session']}/heartbeat", {"active_seconds": 10}),
        ("POST", f"/monitoring/sessions/{d['session']}/events", {"neck_deviation": 30}),
        ("POST", f"/monitoring/sessions/{d['session']}/end", None),
        ("GET", f"/analytics/summary?setup_id={d['setup']}", None),
        ("GET", f"/recommendations?setup_id={d['setup']}", None),
        ("GET", f"/assistant/conversations/{d['conversation']}", None),
        ("DELETE", f"/assistant/conversations/{d['conversation']}", None),
    ]
    for method, path, body in attempts:
        r = bob.request(method, API + path, json=body)
        assert r.status_code == 404, f"{method} {path} -> {r.status_code}"


def test_bob_lists_are_empty(alices_data, bob):
    assert bob.get(f"{API}/setups?include_archived=true").json() == []
    assert bob.get(f"{API}/events").json()["items"] == []
    assert bob.get(f"{API}/monitoring/sessions").json()["items"] == []
    assert bob.get(f"{API}/assistant/conversations").json() == []
    assert bob.get(f"{API}/analytics/summary").json()["alerts"] == 0


def test_compare_with_someone_elses_setup_is_404(alices_data, bob):
    own = create_calibrated_setup(bob, "Bob desk")
    r = bob.get(f"{API}/analytics/compare?setup_ids={own},{alices_data['setup']}")
    assert r.status_code == 404


def test_alice_data_unchanged_after_bobs_attempts(alices_data, bob, alice):
    bob.patch(f"{API}/setups/{alices_data['setup']}", json={"name": "hacked"})
    assert alice.get(f"{API}/setups/{alices_data['setup']}").json()["name"] == "Office desk"


def test_database_rejects_cross_user_references(alices_data, bob):
    """Even a bug in the app could not attach Bob's event to Alice's session."""
    pymysql = pytest.importorskip("pymysql")
    from app.db import get_cursor
    with pytest.raises(pymysql.err.IntegrityError):
        with get_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO posture_events (user_id, setup_id, calibration_id, session_id, neck_deviation) "
                "VALUES (%s, %s, %s, %s, 20)",
                (bob.user["id"], alices_data["setup"], alices_data["calibration"], alices_data["session"]),
            )
