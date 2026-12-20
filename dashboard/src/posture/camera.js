/** Camera access with plain-language errors. The stream never leaves this tab. */

export async function openCamera() {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error("This browser can't use a camera here. Use a current Chrome, Edge or Firefox over https or localhost.");
  }
  try {
    return await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
      audio: false,
    });
  } catch (error) {
    const messages = {
      NotAllowedError: "Camera access is blocked. Allow the camera for this site in your browser's settings, then try again.",
      NotFoundError: "No camera was found. Connect a webcam and try again.",
      NotReadableError: "The camera is being used by another app. Close that app and try again.",
      OverconstrainedError: "Your camera doesn't support the needed video size.",
    };
    throw new Error(messages[error.name] ?? "The camera couldn't be started.");
  }
}

export function closeCamera(stream) {
  stream?.getTracks().forEach((track) => track.stop());
}
