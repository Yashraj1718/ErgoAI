import math

# MediaPipe's fixed landmark indices for the points we care about
NOSE = 0
LEFT_EAR = 7
RIGHT_EAR = 8
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12


def midpoint(p1, p2):
    """Return the (x, y) midpoint between two landmarks."""
    return ((p1.x + p2.x) / 2, (p1.y + p2.y) / 2)


def angle_from_horizontal(p1, p2):
    """
    Angle (degrees) of the line from p1 to p2, relative to horizontal.
    Normalized to (-90, 90] so a level line always reads near 0,
    regardless of point order or which side faces the camera.
    """
    dx = p2.x - p1.x
    dy = p2.y - p1.y
    angle = math.degrees(math.atan2(dy, dx))

    if angle > 90:
        angle -= 180
    elif angle < -90:
        angle += 180

    return angle


def angle_from_vertical(bottom_point, top_point):
    """
    Angle (degrees) between the line from bottom_point to top_point
    and a perfectly vertical line.
    0 = perfectly upright. Larger = more forward/backward lean.
    """
    dx = top_point[0] - bottom_point[0]
    dy = top_point[1] - bottom_point[1]
    # image y grows downward, so we flip dy to treat "up" as positive
    return math.degrees(math.atan2(dx, -dy))


def extract_posture_features(landmarks):
    """
    Given MediaPipe's 33 landmarks for one person, compute posture
    measurements. Returns None if key points aren't visible enough
    (e.g., user stepped out of frame or turned away).
    """
    left_shoulder = landmarks[LEFT_SHOULDER]
    right_shoulder = landmarks[RIGHT_SHOULDER]
    left_ear = landmarks[LEFT_EAR]
    right_ear = landmarks[RIGHT_EAR]

    required = [left_shoulder, right_shoulder, left_ear, right_ear]
    if any(lm.visibility < 0.5 for lm in required):
        return None

    shoulder_tilt = angle_from_horizontal(left_shoulder, right_shoulder)
    head_tilt = angle_from_horizontal(left_ear, right_ear)

    shoulder_mid = midpoint(left_shoulder, right_shoulder)
    ear_mid = midpoint(left_ear, right_ear)
    neck_inclination = angle_from_vertical(shoulder_mid, ear_mid)

    return {
        "shoulder_tilt": shoulder_tilt,
        "head_tilt": head_tilt,
        "neck_inclination": neck_inclination,
    }