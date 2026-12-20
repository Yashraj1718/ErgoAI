/**
 * Posture feature extraction - a line-for-line port of
 * reference/posture_utils.py. Pure functions: no DOM, camera or network.
 *
 * Feature objects keep the Python snake_case keys (shoulder_tilt, ...)
 * because the same names are used in the API payloads and the fixtures.
 */

// MediaPipe's fixed landmark indices for the points we care about
export const NOSE = 0;
export const LEFT_EAR = 7;
export const RIGHT_EAR = 8;
export const LEFT_SHOULDER = 11;
export const RIGHT_SHOULDER = 12;

/** Minimum landmark visibility for a frame to count. */
export const MIN_VISIBILITY = 0.5;

const toDegrees = (radians) => (radians * 180) / Math.PI;

/** Return the [x, y] midpoint between two landmarks. */
export function midpoint(p1, p2) {
  return [(p1.x + p2.x) / 2, (p1.y + p2.y) / 2];
}

/**
 * Angle (degrees) of the line from p1 to p2, relative to horizontal.
 * Folded into [-90, 90] so a level line reads near 0 regardless of point
 * order or which side faces the camera.
 */
export function angleFromHorizontal(p1, p2) {
  const dx = p2.x - p1.x;
  const dy = p2.y - p1.y;
  let angle = toDegrees(Math.atan2(dy, dx));

  if (angle > 90) {
    angle -= 180;
  } else if (angle < -90) {
    angle += 180;
  }

  return angle;
}

/**
 * Angle (degrees) between the line bottomPoint -> topPoint and vertical.
 * 0 = upright; positive/negative = leaning one way or the other.
 * Points are [x, y] pairs.
 */
export function angleFromVertical(bottomPoint, topPoint) {
  const dx = topPoint[0] - bottomPoint[0];
  const dy = topPoint[1] - bottomPoint[1];
  // image y grows downward, so flip dy to treat "up" as positive
  return toDegrees(Math.atan2(dx, -dy));
}

/**
 * Given MediaPipe's 33 landmarks for one person, compute the three posture
 * measurements. Returns null if a required point is not visible enough
 * (user out of frame or turned away).
 *
 * @param {{x:number, y:number, visibility:number}[]} landmarks
 * @returns {{shoulder_tilt:number, head_tilt:number, neck_inclination:number} | null}
 */
export function extractPostureFeatures(landmarks) {
  const leftShoulder = landmarks[LEFT_SHOULDER];
  const rightShoulder = landmarks[RIGHT_SHOULDER];
  const leftEar = landmarks[LEFT_EAR];
  const rightEar = landmarks[RIGHT_EAR];

  const required = [leftShoulder, rightShoulder, leftEar, rightEar];
  if (required.some((lm) => lm.visibility < MIN_VISIBILITY)) {
    return null;
  }

  const shoulderTilt = angleFromHorizontal(leftShoulder, rightShoulder);
  const headTilt = angleFromHorizontal(leftEar, rightEar);

  const shoulderMid = midpoint(leftShoulder, rightShoulder);
  const earMid = midpoint(leftEar, rightEar);
  const neckInclination = angleFromVertical(shoulderMid, earMid);

  return {
    shoulder_tilt: shoulderTilt,
    head_tilt: headTilt,
    neck_inclination: neckInclination,
  };
}
