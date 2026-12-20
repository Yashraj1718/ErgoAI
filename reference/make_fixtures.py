"""
make_fixtures.py
----------------
Runs the ORIGINAL Python posture code on a fixed set of inputs and saves
what it returns to shared/fixtures/posture.json. The JavaScript port is
tested against that file, so the Python code acts as the "oracle": the
known-correct answer the new code must reproduce.

The Python modules are imported and called unchanged. Anything they need
that would touch real hardware or the network (OpenCV, MediaPipe, the
camera, requests, the clock) is replaced with a small fake ("test double").

Usage (from the project root):
    python reference/make_fixtures.py          # rewrite the fixture file
"""

import contextlib
import io
import json
import math
import os
import random
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE_PATH = HERE.parent / "shared" / "fixtures" / "posture.json"
FRAME_SECONDS = 1 / 30  # simulated camera at 30 fps

# Landmark indices the algorithm reads (same constants as posture_utils.py)
LEFT_EAR, RIGHT_EAR, LEFT_SHOULDER, RIGHT_SHOULDER = 7, 8, 11, 12
USED = (LEFT_EAR, RIGHT_EAR, LEFT_SHOULDER, RIGHT_SHOULDER)


# ---------------------------------------------------------------------------
# Test doubles. They are installed in sys.modules BEFORE the reference
# modules are imported, so `import cv2` inside calibration.py gets the fake.
# ---------------------------------------------------------------------------

class FakeClock:
    """Replaces the `time` module inside a reference module."""

    def __init__(self, start=1000.0):
        self.now = start

    def time(self):
        return self.now


class RequestException(Exception):
    pass


def install_fakes():
    cv2 = types.ModuleType("cv2")
    cv2.COLOR_BGR2RGB = 4
    cv2.FONT_HERSHEY_SIMPLEX = 0
    cv2.cvtColor = lambda frame, code: frame
    cv2.putText = lambda *args, **kwargs: None
    cv2.imshow = lambda *args, **kwargs: None
    cv2.waitKey = lambda *args, **kwargs: -1

    mp = types.ModuleType("mediapipe")
    mp.ImageFormat = types.SimpleNamespace(SRGB=1)
    mp.Image = lambda image_format, data: data  # pass the frame straight through

    requests = types.ModuleType("requests")
    requests.exceptions = types.SimpleNamespace(RequestException=RequestException)

    def offline_post(*args, **kwargs):
        raise RequestException("backend offline (fixture generation)")

    requests.post = offline_post

    sys.modules.update({"cv2": cv2, "mediapipe": mp, "requests": requests})


install_fakes()
sys.path.insert(0, str(HERE))

import calibration  # noqa: E402  (imported after the fakes on purpose)
import posture_monitor  # noqa: E402
import posture_rules  # noqa: E402
import posture_utils  # noqa: E402


# ---------------------------------------------------------------------------
# Landmark helpers
# ---------------------------------------------------------------------------

def lm(x, y, visibility=1.0):
    return types.SimpleNamespace(x=x, y=y, visibility=visibility)


def full_landmarks(sparse):
    """sparse: {index: [x, y, visibility]} -> list of 33 landmark objects."""
    points = [lm(0.5, 0.5, 0.0) for _ in range(33)]
    for index, (x, y, v) in sparse.items():
        points[index] = lm(x, y, v)
    return points


def pose(shoulder_deg=0.0, head_deg=0.0, neck_deg=0.0, cx=0.5, scale=1.0,
         swap_sides=False, visibility=None):
    """
    Builds the four landmarks for a person with the given shoulder tilt,
    head tilt and forward neck lean (degrees). Coordinates are normalised
    image coordinates, y grows downward, like MediaPipe.
    """
    half_shoulder = 0.12 * scale
    half_ear = 0.05 * scale
    neck_len = 0.2 * scale
    sy = 0.65

    s_rad = math.radians(shoulder_deg)
    # Person's LEFT shoulder appears on the image's RIGHT side.
    ls = (cx + half_shoulder * math.cos(s_rad), sy + half_shoulder * math.sin(s_rad))
    rs = (cx - half_shoulder * math.cos(s_rad), sy - half_shoulder * math.sin(s_rad))

    n_rad = math.radians(neck_deg)
    ear_mid = (cx + neck_len * math.sin(n_rad), sy - neck_len * math.cos(n_rad))

    h_rad = math.radians(head_deg)
    le = (ear_mid[0] + half_ear * math.cos(h_rad), ear_mid[1] + half_ear * math.sin(h_rad))
    re = (ear_mid[0] - half_ear * math.cos(h_rad), ear_mid[1] - half_ear * math.sin(h_rad))

    if swap_sides:  # person facing away / mirrored input
        ls, rs, le, re = rs, ls, re, le

    vis = visibility or {}
    return {
        LEFT_EAR: [le[0], le[1], vis.get(LEFT_EAR, 0.99)],
        RIGHT_EAR: [re[0], re[1], vis.get(RIGHT_EAR, 0.99)],
        LEFT_SHOULDER: [ls[0], ls[1], vis.get(LEFT_SHOULDER, 0.99)],
        RIGHT_SHOULDER: [rs[0], rs[1], vis.get(RIGHT_SHOULDER, 0.99)],
    }


def sparse_to_json(sparse):
    return {str(k): v for k, v in sparse.items()}


# ---------------------------------------------------------------------------
# Fixture sections
# ---------------------------------------------------------------------------

def feature_cases():
    named = [
        ("upright", pose()),
        ("shoulders tilted +10", pose(shoulder_deg=10)),
        ("shoulders tilted -10", pose(shoulder_deg=-10)),
        ("head tilted +12", pose(head_deg=12)),
        ("head tilted -12", pose(head_deg=-12)),
        ("forward neck 20", pose(neck_deg=20)),
        ("backward neck -20", pose(neck_deg=-20)),
        ("all three at once", pose(shoulder_deg=9, head_deg=-11, neck_deg=25)),
        ("sides swapped (wrap-around branch)", pose(shoulder_deg=5, head_deg=7, swap_sides=True)),
        ("near +90 degrees", pose(shoulder_deg=89.5)),
        ("near -90 degrees", pose(shoulder_deg=-89.5)),
        ("exactly 90 degrees", {
            LEFT_EAR: [0.55, 0.40, 0.99], RIGHT_EAR: [0.45, 0.40, 0.99],
            LEFT_SHOULDER: [0.5, 0.70, 0.99], RIGHT_SHOULDER: [0.5, 0.60, 0.99]}),
        ("small and off-centre person", pose(shoulder_deg=3, cx=0.2, scale=0.4)),
        ("left ear hidden (0.49)", pose(visibility={LEFT_EAR: 0.49})),
        ("right shoulder hidden (0.1)", pose(visibility={RIGHT_SHOULDER: 0.1})),
        ("visibility exactly 0.5 is accepted", pose(visibility={LEFT_SHOULDER: 0.5})),
    ]

    rng = random.Random(42)
    for i in range(40):
        named.append((f"random #{i}", pose(
            shoulder_deg=rng.uniform(-30, 30),
            head_deg=rng.uniform(-30, 30),
            neck_deg=rng.uniform(-40, 40),
            cx=rng.uniform(0.3, 0.7),
            scale=rng.uniform(0.5, 1.5),
            swap_sides=rng.random() < 0.3,
        )))

    cases = []
    for name, sparse in named:
        result = posture_utils.extract_posture_features(full_landmarks(sparse))
        cases.append({"name": name, "landmarks": sparse_to_json(sparse), "expected": result})
    return cases


def rule_cases():
    base = {"shoulder_tilt": 0.0, "head_tilt": 0.0, "neck_inclination": 0.0}
    calibrated = {"shoulder_tilt": 0.5276554018327778, "head_tilt": -1.9704755706210566,
                  "neck_inclination": -0.3465433322098182}  # from the uploaded calibration.json

    def f(s, h, n):
        return {"shoulder_tilt": s, "head_tilt": h, "neck_inclination": n}

    named = [
        ("all at baseline", f(0, 0, 0), base),
        ("shoulder exactly 8 is NOT a violation", f(8.0, 0, 0), base),
        ("shoulder just over 8", f(8.000001, 0, 0), base),
        ("head exactly -8 is NOT a violation", f(0, -8.0, 0), base),
        ("head -8.5", f(0, -8.5, 0), base),
        ("neck exactly 15 is NOT a violation", f(0, 0, 15.0), base),
        ("neck 15.01", f(0, 0, 15.01), base),
        ("neck 14.99", f(0, 0, 14.99), base),
        ("two at once", f(9, 0, -16), base),
        ("all three", f(-20, 20, 40), base),
        ("relative to a real calibration, ok", f(4, 3, 10), calibrated),
        ("relative to a real calibration, neck", f(0.5, -2, 16), calibrated),
    ]
    rng = random.Random(7)
    for i in range(30):
        named.append((f"random #{i}", f(rng.uniform(-30, 30), rng.uniform(-30, 30),
                                        rng.uniform(-40, 40)), calibrated))

    return [{"name": n, "features": feats, "baseline": bl,
             "expected": posture_rules.check_violations(feats, bl)}
            for n, feats, bl in named]


def run_timeline(steps, persistence_seconds=10):
    """steps: list of (time_seconds, violations_dict). Returns per-step results."""
    clock = FakeClock(start=0.0)
    real_time = posture_monitor.time
    posture_monitor.time = clock
    try:
        monitor = posture_monitor.PostureMonitor(persistence_seconds=persistence_seconds)
        results = []
        for t, violations in steps:
            clock.now = t
            fired = monitor.update(violations)
            results.append({"t": t, "violations": violations, "fired": fired,
                            "alert_active": monitor.alert_active,
                            "bad_posture_since": monitor.bad_posture_since})
        return results
    finally:
        posture_monitor.time = real_time


def monitor_cases():
    neck = {"neck_inclination": 17.0}
    head = {"head_tilt": -9.0}
    ok = {}

    def frames(t0, t1, violations, step=0.5):
        out, i = [], 0
        while t0 + i * step <= t1 + 1e-9:
            out.append((t0 + i * step, violations))
            i += 1
        return out

    named = [
        ("sustained bad posture fires once at 10 s", 10, frames(0, 14, neck)),
        ("9.9 s of bad posture never fires", 10,
         [(0.0, neck), (5.0, neck), (9.9, neck), (10.2, ok)]),
        ("a good frame resets the timer", 10,
         frames(0, 6, neck) + [(6.5, ok)] + frames(7, 18, neck)),
        ("switching from head to neck keeps the timer", 10,
         frames(0, 5, head) + frames(5.5, 11, neck)),
        ("after an alert, recovery then a second alert", 10,
         frames(0, 12, neck) + [(12.5, ok)] + frames(13, 24, head)),
        ("frame times with float noise (30 fps)", 10,
         [(i * FRAME_SECONDS, neck) for i in range(0, 330)]),
        ("persistence 0: first bad frame only starts the timer", 0,
         [(0.0, neck), (0.1, neck), (0.2, neck)]),
    ]
    return [{"name": n, "persistence_seconds": p, "steps": [
        {k: r[k] for k in ("t", "violations", "fired", "alert_active", "bad_posture_since")}
        for r in run_timeline(steps, p)]} for n, p, steps in named]


class FakeFrame:
    shape = (480, 640, 3)

    def copy(self):
        return self


class FakeCamera:
    """Serves one frame per read() and advances the clock by one frame."""

    def __init__(self, clock):
        self.clock = clock
        self.reads = 0

    def read(self):
        self.clock.now += FRAME_SECONDS
        self.reads += 1
        return True, FakeFrame()


class FakeLandmarker:
    """Returns the scripted pose for each frame (None = no person found)."""

    def __init__(self, script):
        self.script = script
        self.calls = 0
        self.served = []

    def detect_for_video(self, image, timestamp_ms):
        sparse = self.script(self.calls)
        self.calls += 1
        self.served.append(sparse)
        landmarks = [] if sparse is None else [full_landmarks(sparse)]
        return types.SimpleNamespace(pose_landmarks=landmarks)


def run_calibration_case(script):
    clock = FakeClock(start=1000.0)
    real_time = calibration.time
    calibration.time = clock
    landmarker = FakeLandmarker(script)
    camera = FakeCamera(clock)
    old_cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        os.chdir(tmp)  # calibration.py writes calibration.json to the cwd
        try:
            baseline = calibration.run_calibration(landmarker, camera, start_time=clock.now)
        finally:
            os.chdir(old_cwd)
            calibration.time = real_time
    if baseline is not None:
        baseline = {k: baseline[k] for k in ("shoulder_tilt", "head_tilt", "neck_inclination")}
    frames = [None if s is None else sparse_to_json(s) for s in landmarker.served]
    return frames, baseline


def calibration_cases():
    rng = random.Random(3)
    jitter = [pose(shoulder_deg=rng.gauss(1, 1.5), head_deg=rng.gauss(-2, 2),
                   neck_deg=rng.gauss(3, 2)) for _ in range(400)]

    def only_n_valid(n):
        # One valid frame every 10 frames; nothing visible after the n-th.
        def script(i):
            if i % 10 == 0 and i // 10 < n:
                return jitter[i]
            if i % 3 == 0:
                return None  # nobody detected
            return pose(visibility={LEFT_EAR: 0.2})  # detected but ear hidden
        return script

    named = [
        ("5 s, every frame valid", lambda i: jitter[i]),
        ("only 9 valid frames fails", only_n_valid(9)),
        ("exactly 10 valid frames succeeds", only_n_valid(10)),
        ("nobody in frame fails", lambda i: None),
    ]
    cases = []
    for name, script in named:
        frames, baseline = run_calibration_case(script)
        cases.append({"name": name, "frames": frames, "expected": baseline})
    return cases


def build_fixtures():
    return {
        "generated_by": "reference/make_fixtures.py",
        "thresholds": posture_rules.THRESHOLDS,
        "landmark_indices": {"nose": posture_utils.NOSE, "left_ear": posture_utils.LEFT_EAR,
                             "right_ear": posture_utils.RIGHT_EAR,
                             "left_shoulder": posture_utils.LEFT_SHOULDER,
                             "right_shoulder": posture_utils.RIGHT_SHOULDER},
        "features": feature_cases(),
        "rules": rule_cases(),
        "monitor": monitor_cases(),
        "calibration": calibration_cases(),
    }


def render(fixtures):
    return json.dumps(fixtures, indent=1) + "\n"


def main():
    FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_PATH.write_text(render(build_fixtures()), encoding="utf-8")
    print(f"Wrote {FIXTURE_PATH.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
