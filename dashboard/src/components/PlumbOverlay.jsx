import { useEffect, useRef } from "react";
import { LEFT_EAR, LEFT_SHOULDER, RIGHT_EAR, RIGHT_SHOULDER } from "../posture/postureUtils.js";

/**
 * Draws the measured lines over the camera preview: shoulder line, ear line,
 * the neck line from the shoulder midpoint to the ear midpoint, and a true
 * vertical plumb line for reference. This canvas is display-only; it is
 * never read back or exported.
 */
export function PlumbOverlay({ landmarks, alert }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    const width = Math.round(rect.width * ratio);
    const height = Math.round(rect.height * ratio);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, width, height);
    if (!landmarks) return;

    const point = (i) => ({ x: landmarks[i].x * width, y: landmarks[i].y * height });
    const ls = point(LEFT_SHOULDER), rs = point(RIGHT_SHOULDER);
    const le = point(LEFT_EAR), re = point(RIGHT_EAR);
    const shoulderMid = { x: (ls.x + rs.x) / 2, y: (ls.y + rs.y) / 2 };
    const earMid = { x: (le.x + re.x) / 2, y: (le.y + re.y) / 2 };
    const styles = getComputedStyle(canvas);
    const line = styles.getPropertyValue(alert ? "--strain" : "--aligned").trim() || "#1e6b66";
    const plumb = styles.getPropertyValue("--amber").trim() || "#d99a00";

    ctx.lineCap = "round";
    // Plumb line: a true vertical through the shoulder midpoint.
    ctx.strokeStyle = plumb;
    ctx.lineWidth = 1.5 * ratio;
    ctx.setLineDash([6 * ratio, 6 * ratio]);
    ctx.beginPath();
    ctx.moveTo(shoulderMid.x, shoulderMid.y + 40 * ratio);
    ctx.lineTo(shoulderMid.x, Math.max(0, earMid.y - 60 * ratio));
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.strokeStyle = line;
    ctx.lineWidth = 3 * ratio;
    for (const [a, b] of [[ls, rs], [le, re], [shoulderMid, earMid]]) {
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
    }
    ctx.fillStyle = line;
    for (const p of [ls, rs, le, re]) {
      ctx.beginPath();
      ctx.arc(p.x, p.y, 4 * ratio, 0, Math.PI * 2);
      ctx.fill();
    }
  }, [landmarks, alert]);

  return <canvas ref={canvasRef} className="plumb-overlay" aria-hidden="true" />;
}
