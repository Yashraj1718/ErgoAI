/**
 * MediaPipe Pose Landmarker running in the browser (WebAssembly + WebGL).
 * The model and runtime are served from this app's own /mediapipe/ folder
 * (copied there by scripts/copy-mediapipe.mjs), not from a CDN.
 *
 * Frames are passed straight from the <video> element to the model. They are
 * never drawn to an exported canvas, encoded or sent anywhere.
 */
import { FilesetResolver, PoseLandmarker } from "@mediapipe/tasks-vision";

const WASM_PATH = "/mediapipe/wasm";
const MODEL_PATH = "/mediapipe/pose_landmarker_lite.task"; // same model as the Python version

let landmarkerPromise = null;

async function create() {
  const fileset = await FilesetResolver.forVisionTasks(WASM_PATH);
  const options = (delegate) => ({
    baseOptions: { modelAssetPath: MODEL_PATH, delegate },
    runningMode: "VIDEO",
    numPoses: 1,
  });
  try {
    return await PoseLandmarker.createFromOptions(fileset, options("GPU"));
  } catch {
    // Some machines can't use the WebGL path; the CPU path is slower but works.
    return await PoseLandmarker.createFromOptions(fileset, options("CPU"));
  }
}

/** One shared landmarker for the page; loading it takes a second or two. */
export function getPoseLandmarker() {
  if (!landmarkerPromise) {
    landmarkerPromise = create();
    landmarkerPromise.catch(() => {
      landmarkerPromise = null; // allow a retry after a failure
    });
  }
  return landmarkerPromise;
}
