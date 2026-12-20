import cv2
import mediapipe as mp
import time
import requests
from posture_utils import extract_posture_features
from calibration import run_calibration, load_calibration
from posture_rules import check_violations
from posture_monitor import PostureMonitor


BaseOptions = mp.tasks.BaseOptions
PoseLandmarker = mp.tasks.vision.PoseLandmarker
PoseLandmarkerOptions = mp.tasks.vision.PoseLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

options = PoseLandmarkerOptions(
    base_options=BaseOptions(model_asset_path="models/pose_landmarker_lite.task"),
    running_mode=VisionRunningMode.VIDEO
)
landmarker = PoseLandmarker.create_from_options(options)

camera = cv2.VideoCapture(0)
if not camera.isOpened():
    print("Error: Could not open the camera.")
    exit()

start_time = time.time()

baseline = load_calibration()
if baseline is None:
    baseline = run_calibration(landmarker, camera, start_time)
    if baseline is None:
        camera.release()
        landmarker.close()
        cv2.destroyAllWindows()
        exit()

monitor = PostureMonitor(persistence_seconds=10)

while True:
    success, frame = camera.read()
    if not success:
        print("Error: Could not read a frame from the camera.")
        break

    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
    timestamp_ms = int((time.time() - start_time) * 1000)
    result = landmarker.detect_for_video(mp_image, timestamp_ms)

    if result.pose_landmarks:
        landmarks = result.pose_landmarks[0]
        h, w, _ = frame.shape

        for landmark in landmarks:
            if landmark.visibility > 0.5:
                px, py = int(landmark.x * w), int(landmark.y * h)
                cv2.circle(frame, (px, py), 4, (0, 255, 0), -1)

        features = extract_posture_features(landmarks)
        if features:
            violations = check_violations(features, baseline)
            new_alert = monitor.update(violations)

            if new_alert:
                print("ALERT: Poor posture sustained for 10+ seconds:", violations)
                payload = {
                    "calibration_id": baseline.get("calibration_id"),
                    "shoulder_deviation": violations.get("shoulder_tilt", 0.0),
                    "head_deviation": violations.get("head_tilt", 0.0),
                    "neck_deviation": violations.get("neck_inclination", 0.0),
                }

                try:
                    requests.post(
                        "http://127.0.0.1:8000/events",
                        json=payload,
                        timeout=2,
                    )
                except requests.exceptions.RequestException as e:
                    print("Could not reach backend:", e)

            color = (0, 0, 255) if violations else (0, 255, 0)
            status = "BAD POSTURE" if violations else "OK"
            cv2.putText(frame, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                        0.8, color, 2)

            if monitor.alert_active:
                cv2.putText(frame, "TAKE A BREAK / FIX POSTURE", (10, 65),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

    cv2.imshow("ErgoAI", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

camera.release()
landmarker.close()
cv2.destroyAllWindows()