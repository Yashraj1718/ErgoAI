/** Small shared building blocks: fields, notes, empty states, range tabs, stats. */
import { useId } from "react";
import { Link } from "react-router";

export function Field({ label, hint, error, children, id: givenId }) {
  const generated = useId();
  const id = givenId ?? generated;
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  return (
    <div className={`field${error ? " field-invalid" : ""}`}>
      <label htmlFor={id}>{label}</label>
      {children({ id, "aria-describedby": describedBy, "aria-invalid": error ? true : undefined })}
      {hint && <p id={hintId} className="field-hint">{hint}</p>}
      {error && <p id={errorId} className="field-error">{error}</p>}
    </div>
  );
}

/** A problem with a way forward. Never blames the user; quotes a request id when there is one. */
export function ErrorNote({ error, onRetry, retryLabel = "Try again" }) {
  if (!error) return null;
  return (
    <div className="note note-error" role="alert">
      <p>
        {error.message}
        {error.requestId && <span className="muted"> Reference: {error.requestId}</span>}
      </p>
      {onRetry && (
        <button type="button" className="button button-quiet" onClick={onRetry}>
          {retryLabel}
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, children, action }) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      {children && <p className="muted">{children}</p>}
      {action}
    </div>
  );
}

export function RangeTabs({ value, onChange, options = [7, 30, 90], label = "Time range" }) {
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {options.map((days) => (
        <button
          key={days}
          type="button"
          role="radio"
          aria-checked={value === days}
          className={value === days ? "is-selected" : ""}
          onClick={() => onChange(days)}
        >
          {days === 365 ? "1 year" : `${days} days`}
        </button>
      ))}
    </div>
  );
}

export function Stat({ label, value, detail, tone, wordy = false }) {
  return (
    <div className={`stat${tone ? ` stat-${tone}` : ""}${wordy ? " stat-wordy" : ""}`}>
      <dt>{label}</dt>
      <dd className="num">{value}</dd>
      {detail && <dd className="stat-detail">{detail}</dd>}
    </div>
  );
}

export function SkeletonBlock({ height = 240 }) {
  return <div className="skeleton" style={{ height }} aria-hidden="true" />;
}

export function BackLink({ to, children }) {
  return (
    <Link to={to} className="back-link">
      <span aria-hidden="true">‹</span> {children}
    </Link>
  );
}
