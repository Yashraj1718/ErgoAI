/**
 * Calibration averaging - the pure part of reference/calibration.py.
 *
 * The Python run_calibration() also drove the camera, drew the countdown,
 * POSTed to the backend and wrote calibration.json. In the web app those
 * jobs belong to the monitor screen and the API client (later features);
 * this module only collects features and averages them, with the same
 * rules: a 5-second window and at least 10 usable frames.
 */

export const CALIBRATION_SECONDS = 5;
export const MIN_VALID_FRAMES = 10;

const KEYS = ["shoulder_tilt", "head_tilt", "neck_inclination"];

export class CalibrationCollector {
  constructor() {
    this.collected = { shoulder_tilt: [], head_tilt: [], neck_inclination: [] };
  }

  /** Add one frame's features; null (person not visible) is ignored. */
  add(features) {
    if (!features) return;
    for (const key of KEYS) {
      this.collected[key].push(features[key]);
    }
  }

  get validFrames() {
    return this.collected.shoulder_tilt.length;
  }

  /**
   * The averaged baseline, or null if fewer than MIN_VALID_FRAMES usable
   * frames were collected.
   */
  result() {
    if (this.validFrames < MIN_VALID_FRAMES) {
      return null;
    }
    const baseline = {};
    for (const key of KEYS) {
      const values = this.collected[key];
      const total = values.reduce((sum, value) => sum + value, 0);
      baseline[key] = total / values.length;
    }
    return baseline;
  }
}
