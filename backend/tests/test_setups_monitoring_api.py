import pytest

pytest.importorskip("fastapi", reason="install requirements-dev.txt")
pytest.importorskip("pymysql", reason="install requirements-dev.txt")

import threading

from tests.conftest import BASELINE, create_calibrated_setup

API = "/api/v1"


def test_setup_names_are_unique_per_user(alice, bob):
    assert alice.post(f"{API}/setups", json={"name": "Home"}).status_code == 201
    assert alice.post(f"{API}/setups", json={"name": "Home"}).status_code == 409
    assert bob.post(f"{API}/setups", json={"name": "Home"}).status_code == 201  # different user: fine


def test_recalibration_creates_new_versions(alice):
    setup_id = create_calibrated_setup(alice)
    alice.post(f"{API}/setups/{setup_id}/calibrations", json={**BASELINE, "neck_inclination": 4.0})
    versions = alice.get(f"{API}/setups/{setup_id}/calibrations").json()
    assert [v["version"] for v in versions] == [2, 1]
    assert [v["is_current"] for v in versions] == [True, False]
    assert versions[1]["neck_inclination"] == 1.25  # version 1 untouched


def test_restore_copies_an_old_version_forward(alice):
    setup_id = create_calibrated_setup(alice)
    v1 = alice.get(f"{API}/setups/{setup_id}/calibrations/current").json()
    alice.post(f"{API}/setups/{setup_id}/calibrations", json={**BASELINE, "neck_inclination": 4.0})
    restored = alice.post(f"{API}/setups/{setup_id}/calibrations/{v1['id']}/restore").json()
    assert restored["version"] == 3 and restored["restored_from_version"] == 1
    assert restored["neck_inclination"] == v1["neck_inclination"]


def test_concurrent_recalibrations_get_distinct_versions(alice):
    setup_id = create_calibrated_setup(alice)
    codes = []

    def calibrate():
        codes.append(alice.post(f"{API}/setups/{setup_id}/calibrations", json=BASELINE).status_code)

    threads = [threading.Thread(target=calibrate) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    versions = sorted(v["version"] for v in alice.get(f"{API}/setups/{setup_id}/calibrations").json())
    assert codes == [201] * 4 and versions == [1, 2, 3, 4, 5]


def test_calibration_requires_ten_frames_and_valid_angles(alice):
    setup_id = alice.post(f"{API}/setups", json={"name": "Desk"}).json()["id"]
    r = alice.post(f"{API}/setups/{setup_id}/calibrations", json={**BASELINE, "sample_count": 9})
    assert r.status_code == 422
    r = alice.post(f"{API}/setups/{setup_id}/calibrations", json={**BASELINE, "head_tilt": 400})
    assert r.status_code == 422


def test_monitoring_needs_a_calibration(alice):
    setup_id = alice.post(f"{API}/setups", json={"name": "Desk"}).json()["id"]
    r = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id})
    assert r.status_code == 409 and r.json()["error"]["code"] == "calibration_required"


def test_session_start_returns_the_current_baseline(alice):
    setup_id = create_calibrated_setup(alice)
    started = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).json()
    assert started["calibration"]["version"] == 1
    assert started["calibration"]["neck_inclination"] == 1.25
    assert started["heartbeat_interval_seconds"] == 60


def test_event_validation(alice):
    setup_id = create_calibrated_setup(alice)
    session = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).json()["session_id"]
    url = f"{API}/monitoring/sessions/{session}/events"
    assert alice.post(url, json={}).status_code == 422                      # nothing violated
    assert alice.post(url, json={"neck_deviation": 10}).status_code == 422  # under the 15° threshold
    assert alice.post(url, json={"setup_id": 99, "neck_deviation": 20}).status_code == 422  # unknown field
    first = alice.post(url, json={"neck_deviation": 20, "head_deviation": -9})
    assert first.status_code == 201 and first.json()["calibration_version"] == 1
    assert alice.post(url, json={"neck_deviation": 21}).status_code == 409  # < 9 s after the last one


def test_heartbeat_cannot_claim_more_time_than_has_passed(alice):
    from app.db import get_cursor
    setup_id = create_calibrated_setup(alice)
    session = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).json()["session_id"]
    alice.post(f"{API}/monitoring/sessions/{session}/heartbeat", json={"active_seconds": 36000})
    with get_cursor() as cur:
        cur.execute("SELECT active_seconds FROM monitoring_sessions WHERE id = %s", (session,))
        assert cur.fetchone()["active_seconds"] <= 6  # session is seconds old, +5 s slack


def test_ending_is_idempotent_and_blocks_new_events(alice):
    setup_id = create_calibrated_setup(alice)
    session = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).json()["session_id"]
    assert alice.post(f"{API}/monitoring/sessions/{session}/end").status_code == 204
    assert alice.post(f"{API}/monitoring/sessions/{session}/end").status_code == 204
    r = alice.post(f"{API}/monitoring/sessions/{session}/events", json={"neck_deviation": 20})
    assert r.status_code == 409 and r.json()["error"]["code"] == "session_ended"


def test_a_new_session_ends_the_previous_one(alice):
    setup_id = create_calibrated_setup(alice)
    first = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).json()["session_id"]
    alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id})
    r = alice.post(f"{API}/monitoring/sessions/{first}/heartbeat", json={"active_seconds": 1})
    assert r.status_code == 409


def test_stale_sessions_time_out(alice):
    from app.db import get_cursor
    setup_id = create_calibrated_setup(alice)
    session = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).json()["session_id"]
    with get_cursor(commit=True) as cur:
        cur.execute("UPDATE monitoring_sessions SET last_heartbeat_at = UTC_TIMESTAMP(3) - INTERVAL 10 MINUTE "
                    "WHERE id = %s", (session,))
    r = alice.post(f"{API}/monitoring/sessions/{session}/heartbeat", json={"active_seconds": 1})
    assert r.status_code == 409


def test_archiving_hides_the_setup_and_blocks_monitoring(alice):
    setup_id = create_calibrated_setup(alice)
    alice.post(f"{API}/setups/{setup_id}/archive")
    assert alice.get(f"{API}/setups").json() == []
    assert len(alice.get(f"{API}/setups?include_archived=true").json()) == 1
    assert alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).status_code == 409


def test_analytics_counts_events_and_time(alice):
    from app.db import get_cursor
    setup_id = create_calibrated_setup(alice)
    session = alice.post(f"{API}/monitoring/sessions", json={"setup_id": setup_id}).json()["session_id"]
    alice.post(f"{API}/monitoring/sessions/{session}/events", json={"neck_deviation": 20})
    with get_cursor(commit=True) as cur:  # pretend the session ran for the last hour
        cur.execute("UPDATE monitoring_sessions SET started_at = UTC_TIMESTAMP(3) - INTERVAL 1 HOUR, "
                    "active_seconds = 3600 WHERE id = %s", (session,))
    summary = alice.get(f"{API}/analytics/summary?days=7").json()
    assert summary["alerts"] == 1 and summary["by_issue"]["neck"] == 1
    assert summary["monitored_hours"] == 1.0 and summary["alerts_per_hour"] == 1.0
    series = alice.get(f"{API}/analytics/timeseries?days=7&bucket=day").json()["points"]
    assert len(series) == 7 and sum(p["alerts"] for p in series) == 1
    assert alice.get(f"{API}/analytics/summary?days=8").status_code == 422
