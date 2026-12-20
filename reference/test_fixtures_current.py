"""
Fails if shared/fixtures/posture.json no longer matches what the Python
reference code produces - for example, someone changed a threshold in
posture_rules.py but forgot to regenerate the fixtures.

Run from the project root:  python -m pytest reference
"""

from make_fixtures import FIXTURE_PATH, build_fixtures, render


def test_fixture_file_is_up_to_date():
    assert FIXTURE_PATH.exists(), "Run: python reference/make_fixtures.py"
    assert FIXTURE_PATH.read_text(encoding="utf-8") == render(build_fixtures()), (
        "Fixtures are stale. Run: python reference/make_fixtures.py"
    )


def test_fixtures_cover_the_important_edges():
    fixtures = build_fixtures()
    names = {case["name"] for case in fixtures["rules"]}
    assert "shoulder exactly 8 is NOT a violation" in names
    calibrations = {case["name"]: case["expected"] for case in fixtures["calibration"]}
    assert calibrations["only 9 valid frames fails"] is None
    assert calibrations["exactly 10 valid frames succeeds"] is not None
