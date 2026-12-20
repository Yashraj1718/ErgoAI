# How far (degrees) a measurement can deviate from baseline
# before we consider it a posture violation at all.
THRESHOLDS = {
    "shoulder_tilt": 8,
    "head_tilt": 8,
    "neck_inclination": 15,
}


def check_violations(features, baseline):
    """
    Compares live features against the calibrated baseline.
    Returns a dict of {measurement_name: deviation} for every
    measurement that exceeded its threshold. An empty dict means
    posture is currently fine.
    """
    violations = {}
    for key, threshold in THRESHOLDS.items():
        deviation = features[key] - baseline[key]
        if abs(deviation) > threshold:
            violations[key] = deviation
    return violations