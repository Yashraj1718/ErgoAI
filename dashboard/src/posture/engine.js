/**
 * PostureEngine: runs pose detection on a <video> element, frame by frame,
 * and reports landmarks + features (postureUtils.js) to a callback.
 *
 * Detection is driven by requestVideoFrameCallback (once per new video frame)
 * and capped at ~15 fps: the 10-second persistence rule is time-based, so a
 * lower frame rate gives the same alerts for much less CPU. Browsers pause
 * these callbacks in hidden tabs; the monitor screen shows that as "paused".
 */
import { getPoseLandmarker } from "./landmarker.js";
import { extractPostureFeatures } from "./postureUtils.js";

const MIN_FRAME_MS = 66; // ~15 detections per second

export class PostureEngine {
  constructor(onResult) {
    this.onResult = onResult;
    this.video = null;
    this.landmarker = null;
    this.running = false;
    this.lastDetection = 0;
    this.lastTimestamp = 0;
    this.pending = null;
  }

  async load() {
    this.landmarker = await getPoseLandmarker();
  }

  /** The video element can change (e.g. moved into the pop-out window). */
  setVideo(video) {
    this.cancel();
    this.video = video;
    if (this.running) this.schedule();
  }

  start() {
    if (!this.landmarker) throw new Error("call load() first");
    this.running = true;
    this.schedule();
  }

  stop() {
    this.running = false;
    this.cancel();
  }

  cancel() {
    if (!this.pending) return;
    const { kind, id, video } = this.pending;
    if (kind === "rvfc") video.cancelVideoFrameCallback?.(id);
    else clearTimeout(id);
    this.pending = null;
  }

  schedule() {
    const video = this.video;
    if (!this.running || !video) return;
    if (typeof video.requestVideoFrameCallback === "function") {
      const id = video.requestVideoFrameCallback(() => this.tick());
      this.pending = { kind: "rvfc", id, video };
    } else {
      this.pending = { kind: "timer", id: setTimeout(() => this.tick(), MIN_FRAME_MS) };
    }
  }

  tick() {
    this.pending = null;
    if (!this.running) return;
    const video = this.video;
    const now = performance.now();

    if (video && video.readyState >= 2 && now - this.lastDetection >= MIN_FRAME_MS) {
      // MediaPipe requires strictly increasing timestamps in VIDEO mode.
      const timestamp = Math.max(now, this.lastTimestamp + 1);
      this.lastTimestamp = timestamp;
      this.lastDetection = now;
      let landmarks = null;
      try {
        const result = this.landmarker.detectForVideo(video, timestamp);
        landmarks = result.landmarks?.[0] ?? null;
      } catch (error) {
        console.warn("Pose detection failed for one frame", error);
      }
      const features = landmarks ? extractPostureFeatures(landmarks) : null;
      this.onResult({ landmarks, features, now });
    }
    this.schedule();
  }
}

/** Deviation of each live measurement from the baseline (degrees). */
export function deviationsFrom(features, baseline) {
  if (!features || !baseline) return null;
  return {
    shoulder_tilt: features.shoulder_tilt - baseline.shoulder_tilt,
    head_tilt: features.head_tilt - baseline.head_tilt,
    neck_inclination: features.neck_inclination - baseline.neck_inclination,
  };
}

/** Event payload: violated measurements carry their deviation, the rest 0 (original convention). */
export function eventPayload(violations) {
  return {
    shoulder_deviation: violations.shoulder_tilt ?? 0,
    head_deviation: violations.head_tilt ?? 0,
    neck_deviation: violations.neck_inclination ?? 0,
  };
}
