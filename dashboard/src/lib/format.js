export const ISSUES = [
  { key: "shoulder", label: "Uneven shoulders", short: "Shoulders", series: "var(--series-1)" },
  { key: "head", label: "Head tilt", short: "Head", series: "var(--series-2)" },
  { key: "neck", label: "Forward neck", short: "Neck", series: "var(--series-3)" },
];

export const issueLabel = (key) => ISSUES.find((i) => i.key === key)?.label ?? "None";

/** Series colour for an entity, by its stable position (colour follows the entity). */
export const seriesColor = (index) => `var(--series-${(index % 6) + 1})`;

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });
const rateFormat = new Intl.NumberFormat(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export const formatNumber = (value) => (value == null ? "–" : number.format(value));
export const formatRate = (value) => (value == null ? "–" : rateFormat.format(value));

export function formatHours(hours) {
  if (hours == null) return "–";
  if (hours < 1) return `${Math.round(hours * 60)} min`;
  return `${number.format(hours)} h`;
}

export function formatDegrees(value) {
  if (value == null || Number.isNaN(value)) return "–";
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return `${sign}${Math.abs(value).toFixed(1)}°`;
}

export function formatDate(iso, options = { day: "numeric", month: "short", year: "numeric" }) {
  if (!iso) return "–";
  return new Date(iso).toLocaleDateString(undefined, options);
}

export function formatDateTime(iso) {
  if (!iso) return "–";
  return new Date(iso).toLocaleString(undefined, {
    day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
  });
}

/** Labels for analytics buckets, which arrive as local dates ("2026-12-07"). */
export function formatBucket(isoDate, bucket) {
  const [y, m, d] = isoDate.split("-").map(Number);
  const date = new Date(y, m - 1, d); // local date, no time zone shift
  if (bucket === "month") return date.toLocaleDateString(undefined, { month: "short", year: "numeric" });
  const text = date.toLocaleDateString(undefined, { day: "numeric", month: "short" });
  return bucket === "week" ? `Week of ${text}` : text;
}

export function formatHour(hour) {
  return new Date(2000, 0, 1, hour).toLocaleTimeString(undefined, { hour: "numeric" });
}

export function relativeChange(percent) {
  if (percent == null) return null;
  if (percent === 0) return "Same as the previous period";
  const direction = percent < 0 ? "fewer" : "more";
  return `${Math.abs(percent).toFixed(0)}% ${direction} than the period before`;
}
