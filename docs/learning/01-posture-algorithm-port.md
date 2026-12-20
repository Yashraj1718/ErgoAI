# Feature 1 — Porting the posture logic to JavaScript

## 1. Why we need it

ErgoAI is becoming a web app in which the camera and pose detection run in the
user's browser, so video never leaves their device. Browsers run JavaScript, so
the posture checks written in Python (`posture_utils.py`, `posture_rules.py`,
`posture_monitor.py`, `calibration.py`) need a JavaScript version.

A rewrite is where silent bugs creep in: a `>` that becomes `>=`, an angle whose
sign flips, a timer that resets one frame too early. None of these crash; they
just change when alerts fire. So this feature is two deliverables:

1. the JavaScript port, and
2. tests that prove it gives the same answers as the Python code.

Camera, MediaPipe-in-the-browser and the monitor screen are a later feature.
Keeping the logic separate from I/O is what makes it testable without a camera.

## 2. Architecture and data flow

```
video frame ──► MediaPipe ──► 33 landmarks {x, y, visibility}      (later feature)
                                   │
                                   ▼
        extractPostureFeatures()  →  {shoulder_tilt, head_tilt, neck_inclination} | null
                                   │
                                   ▼
        checkViolations(features, baseline)  →  {} or {neck_inclination: 17.4, …}
                                   │
                                   ▼
        monitor.update(violations, now)  →  true only on the frame a NEW alert fires

calibration: 5 s of features ──► CalibrationCollector ──► averaged baseline | null (< 10 frames)
```

**The oracle approach.** The original Python files were moved, unchanged, into
`reference/`. A script runs them on 109 prepared inputs and saves the outputs
to `shared/fixtures/posture.json`. The JavaScript tests read the same inputs and
must produce the same outputs. The Python code is the *oracle*: the trusted
source of right answers.

```
reference/*.py ──(make_fixtures.py)──► shared/fixtures/posture.json ◄──(npm test)── dashboard/src/posture/*.js
                                                 ▲
                 test_fixtures_current.py ───────┘  (fails if the file is stale)
```

## 3. The code, file by file

| File | What it does | What to notice |
| --- | --- | --- |
| `reference/` (5 `.py` files) | Your original detector | Not edited. Still runs with `python reference/main.py` from the project root |
| `reference/make_fixtures.py` | Builds the test inputs, runs the Python functions, writes the JSON | Uses **test doubles** for OpenCV, MediaPipe, the camera, `requests` and the clock, so `run_calibration()` runs for real with no hardware |
| `reference/test_fixtures_current.py` | pytest: regenerates the fixtures in memory and compares with the saved file | Catches "changed a threshold, forgot to regenerate" |
| `shared/fixtures/posture.json` | 56 feature cases, 42 rule cases, 7 timelines, 4 calibrations | Committed to git so both languages read the same file |
| `dashboard/src/posture/postureUtils.js` | Angles from landmarks | Same indices (7, 8, 11, 12), same 0.5 visibility gate, same wrap-around |
| `dashboard/src/posture/postureRules.js` | Thresholds and `checkViolations` | `hasViolations()` exists because `{}` is truthy in JS |
| `dashboard/src/posture/postureMonitor.js` | 10-second persistence | `update(violations, now)` takes the time as an argument |
| `dashboard/src/posture/calibration.js` | `CalibrationCollector` | Only the averaging; camera, countdown and saving move to later features |
| `dashboard/src/posture/posture.test.js` | 112 parity tests | Node's built-in `node:test`, no install needed |

## 4. Important functions, libraries and decisions

**`Math.atan2(dy, dx)`** returns the angle of a vector in radians, between −π
and π, using the signs of both arguments to pick the correct quadrant. Plain
`atan(dy/dx)` cannot tell (1, 1) from (−1, −1) and divides by zero on a
vertical line.

**Angle folding.** A line from left shoulder to right shoulder points left
(~180°) or right (~0°) depending on which way the person faces. Folding values
above 90° down by 180° makes "level" read near 0 either way. The fixtures
revealed a detail worth knowing: a perfectly vertical line gives **−90**, not
+90, so the Python docstring's "(−90, 90]" is really "[−90, 90]". The port keeps
the exact behaviour, edge included.

**Dependency injection for time.** Python's monitor calls `time.time()` inside
`update()`, so testing a 10-second rule means waiting 10 seconds or patching
the module. The JS version takes `now` as a parameter, defaulting to
`performance.now() / 1000`. Tests pass `0, 0.5, 1.0 …` and finish in
milliseconds. `performance.now()` is a *monotonic* clock: it never jumps when
the system clock is changed, which `Date.now()` can.

**Test doubles.** `make_fixtures.py` puts fake `cv2`, `mediapipe` and `requests`
modules into `sys.modules` *before* importing `calibration.py`, so its
`import cv2` receives the fake. The fake camera advances a fake clock by 1/30 s
per frame, which makes the 5-second calibration loop run 151 frames instantly
and the same way every time.

**Floating-point tolerance.** About a third of the angles differ between Python
and JavaScript in the last bits (≤ 3 × 10⁻¹⁴ degrees). That is because the two
languages use different math libraries to compute `atan2`, not a bug. The tests
compare within 10⁻⁹°. I first tried to make calibration averages bit-identical
by copying Python 3.12's compensated `sum()`, then removed it: the `atan2`
differences come first, so the extra code bought nothing. Lesson: measure where
the difference comes from before adding complexity.

**Naming.** Function names are camelCase (JavaScript style). Feature *data* keeps
the Python snake_case keys (`shoulder_tilt`), because the same objects will be
sent to the API, so no renaming layer is needed.

**Node's test runner.** `node:test` and `node:assert` ship with Node 18+. Run
the tests with `npm test` in `dashboard/` (script: `node --test "src/**/*.test.js"`).

## 5–6. API and database

None in this feature: it is pure logic. The baseline object produced here
becomes the body of `POST /setups/{id}/calibrations` in feature 4, and the
violations object becomes the body of the event endpoint in feature 5.

## 7. Security and privacy

- These functions receive landmarks and return three numbers. Nothing here can
  send data anywhere: no `fetch`, no DOM, no storage. That is the privacy
  boundary in code form, and it is easy to audit because the module is small
  and pure.
- Later, the server must still validate these numbers (bounds of ±180°). Any
  client-side code can be modified by a user, so the server never assumes the
  browser computed them honestly.

## 8. Alternatives considered

| Option | Why not |
| --- | --- |
| Run Python in the browser (Pyodide) | About a 10 MB download and slow start, to run 120 lines of maths |
| Send landmarks to the server and check there | Breaks the privacy rule; adds network delay per frame |
| Port without the Python oracle | No proof the behaviour is unchanged |
| Hand-write expected values in JS tests | Tests your understanding of the code, not the code itself; easy to get both wrong the same way |
| Jest / Vitest | Fine choices; `node:test` needs no install. Vitest can be added with the frontend |

## 9. Proof the tests work

The code was broken on purpose twice:

| Change | Result |
| --- | --- |
| `>` → `>=` in `checkViolations` | 3 tests fail (the "exactly 8° / 15°" cases) |
| `!hasViolations(v)` → `!v` in the monitor (the Python-truthiness trap) | 3 tests fail |

Tests that never fail when the code is wrong are worthless. This check is a
manual form of **mutation testing**.

## 10. Interview questions

**Q: How do you make sure a rewrite didn't change behaviour?**
Treat the old implementation as an oracle: generate input–output pairs from it
(golden or snapshot tests) and make the new code reproduce them. Include edge
cases: boundaries, wrap-arounds, missing data. Then check that the tests
actually fail when you deliberately break the code.

**Q: What is dependency injection, and why did you use it here?**
Passing a component's dependencies in from outside instead of creating them
inside. The monitor's dependency is the clock. Injecting it makes time-based
logic deterministic and instant to test.

**Q: What are test doubles? Name a few types.**
Stand-ins for real dependencies. *Stub*: returns canned answers (the fake
landmarker). *Fake*: a working lightweight version (the fake clock). *Mock*:
also records calls so you can assert on them. *Spy*: wraps the real thing and
records calls.

**Q: Why not compare floats with `===`?**
Floating-point results depend on operation order and library implementation,
so equal maths can differ in the last bits. Compare within a tolerance suited
to the domain, here 10⁻⁹ degrees against thresholds of 8°.

**Q: `Math.atan2` vs `Math.atan`?**
`atan2(y, x)` uses both signs to return the full −π…π range and handles x = 0;
`atan(y/x)` loses the quadrant and fails on x = 0.

**Q: What's the difference between `performance.now()` and `Date.now()`?**
`Date.now()` is wall-clock time and can jump (NTP sync, user changes the clock).
`performance.now()` is monotonic and high-resolution, the right choice for
measuring durations.

**Q: What's a truthiness difference between Python and JavaScript that can
bite you when porting?**
Empty containers: `{}` and `[]` are falsy in Python but truthy in JavaScript.
`"0"` is truthy in both, but `0` and `""` are falsy in both.

**Q: Why keep the logic in pure functions?**
Pure functions (same input → same output, no side effects) are trivially
testable, reusable (browser, Node, a Web Worker) and easy to reason about. I/O
lives at the edges of the system and calls into them.
