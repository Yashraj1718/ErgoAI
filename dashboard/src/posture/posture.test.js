/**
 * Parity tests: the JavaScript posture logic must reproduce the outputs of
 * the original Python code, saved in shared/fixtures/posture.json by
 * reference/make_fixtures.py.
 *
 * Run:  npm test   (from dashboard/)   - uses Node's built-in test runner.
 */
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import * as utils from "./postureUtils.js";
import { THRESHOLDS, checkViolations, hasViolations } from "./postureRules.js";
import { PostureMonitor } from "./postureMonitor.js";
import { CalibrationCollector } from "./calibration.js";

const fixtures = JSON.parse(
  readFileSync(new URL("../../../shared/fixtures/posture.json", import.meta.url), "utf8"),
);

// Python and JavaScript use different math libraries for atan2, so about a
// third of the angles differ in the last bits (up to ~3e-14 degrees).
// 1e-9 degrees is far below anything a threshold could notice.
const TOLERANCE = 1e-9; // degrees

/** Rebuilds MediaPipe's 33-landmark array from the fixture's sparse form. */
function toLandmarks(sparse) {
  const points = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, visibility: 0 }));
  for (const [index, [x, y, visibility]] of Object.entries(sparse)) {
    points[Number(index)] = { x, y, visibility };
  }
  return points;
}

/** Asserts two {name: number} objects have the same keys and close values. */
function assertSameMeasurements(actual, expected, label) {
  if (expected === null) {
    assert.equal(actual, null, `${label}: expected null`);
    return;
  }
  assert.notEqual(actual, null, `${label}: expected measurements, got null`);
  assert.deepEqual(Object.keys(actual).sort(), Object.keys(expected).sort(), `${label}: keys`);
  for (const key of Object.keys(expected)) {
    const diff = Math.abs(actual[key] - expected[key]);
    assert.ok(diff <= TOLERANCE, `${label}: ${key} differs by ${diff}`);
  }
}

describe("constants match the Python reference", () => {
  test("thresholds", () => {
    assert.deepEqual({ ...THRESHOLDS }, fixtures.thresholds);
  });

  test("landmark indices", () => {
    const i = fixtures.landmark_indices;
    assert.equal(utils.NOSE, i.nose);
    assert.equal(utils.LEFT_EAR, i.left_ear);
    assert.equal(utils.RIGHT_EAR, i.right_ear);
    assert.equal(utils.LEFT_SHOULDER, i.left_shoulder);
    assert.equal(utils.RIGHT_SHOULDER, i.right_shoulder);
  });
});

describe("extractPostureFeatures", () => {
  for (const c of fixtures.features) {
    test(c.name, () => {
      const actual = utils.extractPostureFeatures(toLandmarks(c.landmarks));
      assertSameMeasurements(actual, c.expected, c.name);
    });
  }
});

describe("checkViolations", () => {
  for (const c of fixtures.rules) {
    test(c.name, () => {
      assertSameMeasurements(checkViolations(c.features, c.baseline), c.expected, c.name);
    });
  }

  test("an empty result is falsy only through hasViolations()", () => {
    const none = checkViolations(
      { shoulder_tilt: 0, head_tilt: 0, neck_inclination: 0 },
      { shoulder_tilt: 0, head_tilt: 0, neck_inclination: 0 },
    );
    assert.equal(Boolean(none), true); // {} is truthy in JS - the porting trap
    assert.equal(hasViolations(none), false);
  });
});

describe("PostureMonitor (10-second persistence)", () => {
  for (const c of fixtures.monitor) {
    test(c.name, () => {
      const monitor = new PostureMonitor(c.persistence_seconds);
      for (const step of c.steps) {
        const fired = monitor.update(step.violations, step.t);
        const at = `t=${step.t}`;
        assert.equal(fired, step.fired, `${at}: fired`);
        assert.equal(monitor.alertActive, step.alert_active, `${at}: alertActive`);
        assert.equal(monitor.badPostureSince, step.bad_posture_since, `${at}: badPostureSince`);
      }
    });
  }
});

describe("CalibrationCollector", () => {
  for (const c of fixtures.calibration) {
    test(c.name, () => {
      const collector = new CalibrationCollector();
      for (const frame of c.frames) {
        // null = MediaPipe found nobody, so there are no features to add
        collector.add(frame === null ? null : utils.extractPostureFeatures(toLandmarks(frame)));
      }
      assertSameMeasurements(collector.result(), c.expected, c.name);
    });
  }
});
