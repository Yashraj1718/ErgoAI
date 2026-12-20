import { useId } from "react";
import { formatDegrees } from "../lib/format.js";

/**
 * A spirit-level vial for one measurement. The bubble slides with the live
 * deviation from the calibrated baseline; the two etched lines are the
 * tolerance (±threshold). While a measurement is out of tolerance the tube
 * fills with amber as the 10-second persistence timer runs.
 *
 * state: "idle" (not in view) | "aligned" | "drifting" | "alert"
 */
const W = 320;
const TUBE = { x: 8, y: 12, w: 304, h: 28 };

export function LevelVial({ label, deviation, threshold, state, progress = 0, compact = false }) {
  const rawId = useId();
  const clipId = `vial-${rawId.replace(/[^a-zA-Z0-9]/g, "")}`;
  const range = threshold * 2.5;
  const toX = (value) => {
    const clamped = Math.max(-range, Math.min(range, value));
    return TUBE.x + TUBE.w / 2 + (clamped / range) * (TUBE.w / 2 - 18);
  };
  const hasValue = deviation != null && state !== "idle";
  const bubbleX = hasValue ? toX(deviation) : TUBE.x + TUBE.w / 2;
  const fillWidth = Math.max(0, Math.min(1, progress)) * TUBE.w;

  const summary = hasValue
    ? `${label}: ${formatDegrees(deviation)} from your baseline, ${state === "aligned" ? "within" : "outside"} the ±${threshold}° tolerance`
    : `${label}: not in view`;

  return (
    <div className={`vial vial-${state}${compact ? " vial-compact" : ""}`}>
      <div className="vial-head">
        <span className="vial-label">{label}</span>
        <span className="vial-value num" aria-hidden="true">{hasValue ? formatDegrees(deviation) : "–"}</span>
      </div>
      <svg viewBox={`0 0 ${W} 52`} className="vial-svg" role="img" aria-label={summary}>
        <defs>
          <clipPath id={clipId}>
            <rect x={TUBE.x} y={TUBE.y} width={TUBE.w} height={TUBE.h} rx={TUBE.h / 2} />
          </clipPath>
        </defs>
        <rect className="vial-tube" x={TUBE.x} y={TUBE.y} width={TUBE.w} height={TUBE.h} rx={TUBE.h / 2} />
        <g clipPath={`url(#${clipId})`}>
          <rect className="vial-fill" x={TUBE.x} y={TUBE.y} width={fillWidth} height={TUBE.h} />
        </g>
        <line className="vial-etch" x1={toX(-threshold)} x2={toX(-threshold)} y1={TUBE.y + 3} y2={TUBE.y + TUBE.h - 3} />
        <line className="vial-etch" x1={toX(threshold)} x2={toX(threshold)} y1={TUBE.y + 3} y2={TUBE.y + TUBE.h - 3} />
        <line className="vial-centre" x1={toX(0)} x2={toX(0)} y1={TUBE.y + TUBE.h + 4} y2={TUBE.y + TUBE.h + 9} />
        {hasValue && (
          <ellipse className="vial-bubble" cx={bubbleX} cy={TUBE.y + TUBE.h / 2} rx="15" ry="9" />
        )}
      </svg>
      {!compact && <p className="vial-tolerance">Tolerance ±{threshold}°</p>}
    </div>
  );
}
