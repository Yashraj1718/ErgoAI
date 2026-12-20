/**
 * Copies MediaPipe's WebAssembly runtime and the pose model into public/,
 * so the app serves them from its own origin. No CDN is involved: nobody
 * else learns when the camera model is loaded, and the Content-Security-Policy
 * can stay `'self'`-only. Runs automatically after `npm install`.
 */
import { copyFileSync, cpSync, existsSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const wasmSource = join(root, "node_modules", "@mediapipe", "tasks-vision", "wasm");
const modelSource = join(root, "..", "models", "pose_landmarker_lite.task");
const target = join(root, "public", "mediapipe");

mkdirSync(target, { recursive: true });

if (existsSync(wasmSource)) {
  cpSync(wasmSource, join(target, "wasm"), { recursive: true });
  console.log("MediaPipe: copied WASM runtime to public/mediapipe/wasm");
} else {
  console.warn("MediaPipe: @mediapipe/tasks-vision is not installed yet; run npm install.");
}

if (existsSync(modelSource)) {
  copyFileSync(modelSource, join(target, "pose_landmarker_lite.task"));
  console.log("MediaPipe: copied pose model to public/mediapipe/");
} else {
  console.warn(`MediaPipe: model not found at ${modelSource}`);
}
