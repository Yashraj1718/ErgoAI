"""
Posture constants the server needs to sanity-check what browsers send.

They must equal the thresholds in reference/posture_rules.py and
dashboard/src/posture/postureRules.js; tests/test_posture_constants.py
compares them with shared/fixtures/posture.json so they cannot drift.
"""

THRESHOLDS = {
    "shoulder_tilt": 8,
    "head_tilt": 8,
    "neck_inclination": 15,
}

PERSISTENCE_SECONDS = 10

# An alert needs 10 s of continuous bad posture, so a genuine client can
# never send two events for one session less than 10 s apart. The server
# rejects anything under 9 s (1 s of slack for network jitter).
MIN_SECONDS_BETWEEN_EVENTS = 9

# Event field -> threshold key
DEVIATION_FIELDS = {
    "shoulder_deviation": "shoulder_tilt",
    "head_deviation": "head_tilt",
    "neck_deviation": "neck_inclination",
}
