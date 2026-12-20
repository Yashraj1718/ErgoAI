import time
import json
import cv2
import mediapipe as mp
import requests
from posture_utils import extract_posture_features

CALIBRATION_FILE = "calibration.json"


def run_calibration(landmarker, camera, start_time, duration_seconds=5):
    """
    Collects posture features while the user sits normally, and
    returns the averaged baseline. Returns None if too few valid
    frames were captured (e.g. user wasn't visible enough).
    """
    collected = {"shoulder_tilt": [], "head_tilt": [], "neck_inclination": []}
    calibration_start = time.time()

    while time.time() - calibration_start < duration_seconds:
        success, frame = camera.read()
        if not success:
            continue

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        timestamp_ms = int((time.time() - start_time) * 1000)
        result = landmarker.detect_for_video(mp_image, timestamp_ms)

        if result.pose_landmarks:
            features = extract_posture_features(result.pose_landmarks[0])
            if features:
                for key in collected:
                    collected[key].append(features[key])

        remaining = int(duration_seconds - (time.time() - calibration_start)) + 1
        display = frame.copy()
        cv2.putText(display, f"Calibrating... sit normally ({remaining}s)",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.imshow("ErgoAI", display)
        cv2.waitKey(1)

    if len(collected["shoulder_tilt"]) < 10:
        print("Calibration failed: not enough valid frames. Make sure you're visible to the camera.")
        return None

    baseline = {key: sum(values) / len(values) for key, values in collected.items()}

    calibration_id = None
    try:
        response = requests.post(
            "http://127.0.0.1:8000/calibration",
            json=baseline,
            timeout=3,
        )
        response.raise_for_status()
        calibration_id = response.json()["id"]
    except requests.exceptions.RequestException as e:
        print("Could not save calibration to backend:", e)

    baseline["calibration_id"] = calibration_id

    with open(CALIBRATION_FILE, "w") as f:
        json.dump(baseline, f)

    print("Calibration complete:", baseline)
    return baseline


def load_calibration():
    try:
        with open(CALIBRATION_FILE, "r") as f:
            return json.load(f)
    except FileNotFoundError:
        return None