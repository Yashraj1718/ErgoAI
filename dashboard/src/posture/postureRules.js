/**
 * Posture rules - port of reference/posture_rules.py.
 *
 * How far (degrees) a measurement can deviate from the calibrated
 * baseline before it counts as a violation.
 */
export const THRESHOLDS = Object.freeze({
  shoulder_tilt: 8,
  head_tilt: 8,
  neck_inclination: 15,
});

/**
 * Compares live features against the calibrated baseline.
 * Returns {measurementName: deviation} for every measurement whose
 * |deviation| is strictly greater than its threshold. An empty object
 * means posture is currently fine - use hasViolations() to test that,
 * because an empty object is truthy in JavaScript.
 */
export function checkViolations(features, baseline) {
  const violations = {};
  for (const [key, threshold] of Object.entries(THRESHOLDS)) {
    const deviation = features[key] - baseline[key];
    if (Math.abs(deviation) > threshold) {
      violations[key] = deviation;
    }
  }
  return violations;
}

/** Python's `if violations:` - true when at least one measurement is off. */
export function hasViolations(violations) {
  return violations != null && Object.keys(violations).length > 0;
}
