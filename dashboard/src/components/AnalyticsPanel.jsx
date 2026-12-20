import { analyticsApi } from "../api/client.js";
import { useApi } from "../lib/useApi.js";
import { formatHours, formatNumber, formatRate, issueLabel, relativeChange } from "../lib/format.js";
import { HourlyChart, IssueChart, RateChart } from "./charts.jsx";
import { ErrorNote, SkeletonBlock, Stat } from "./ui.jsx";

/**
 * Summary figures and charts for one period, for all setups (setupId
 * undefined) or a single setup. Used by Overview and Setup detail.
 */
export function AnalyticsPanel({ days, setupId }) {
  const bucket = days <= 30 ? "day" : "week";
  const summary = useApi(() => analyticsApi.summary(days, setupId), [days, setupId]);
  const series = useApi(() => analyticsApi.timeseries(days, bucket, setupId), [days, bucket, setupId]);
  const hourly = useApi(() => analyticsApi.hourly(days, setupId), [days, setupId]);

  const s = summary.data;
  const change = relativeChange(s?.alerts_per_hour_change_percent);
  const better = s?.alerts_per_hour_change_percent != null && s.alerts_per_hour_change_percent < 0;

  return (
    <div className="analytics" aria-busy={summary.loading || series.loading}>
      <ErrorNote error={summary.error} onRetry={summary.reload} />

      {s ? (
        <dl className="stats">
          <Stat label="Alerts per monitored hour" value={formatRate(s.alerts_per_hour)}
            detail={change} tone={change ? (better ? "good" : "watch") : undefined} />
          <Stat label="Alerts" value={formatNumber(s.alerts)} />
          <Stat label="Monitored" value={formatHours(s.monitored_hours)} />
          <Stat label="Most common issue" value={issueLabel(s.dominant_issue)} wordy />
        </dl>
      ) : (
        !summary.error && <SkeletonBlock height={96} />
      )}

      <div className="chart-grid">
        <div className="chart-wide">
          {series.data ? <RateChart points={series.data.points} bucket={series.data.bucket} /> : <SkeletonBlock height={300} />}
          <ErrorNote error={series.error} onRetry={series.reload} />
        </div>
        <div>{s ? <IssueChart byIssue={s.by_issue} /> : <SkeletonBlock height={200} />}</div>
        <div>
          {hourly.data ? <HourlyChart hours={hourly.data.hours} /> : <SkeletonBlock height={260} />}
          <ErrorNote error={hourly.error} onRetry={hourly.reload} />
        </div>
      </div>
    </div>
  );
}
