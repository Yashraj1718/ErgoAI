/**
 * Analytics charts (Recharts). Conventions, from the data-viz guidelines:
 * one y-axis per chart (never two scales), thin marks with 4px rounded ends
 * on the baseline, a recessive grid, a hover tooltip on every chart, colour
 * that follows the entity (an issue or a setup), and a table view for every
 * chart so no reading depends on colour or hover alone.
 */
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ISSUES,
  formatBucket,
  formatHour,
  formatHours,
  formatRate,
} from "../lib/format.js";

const AXIS = { stroke: "var(--slate)", fontSize: 12, tickLine: false };
const GRID = <CartesianGrid stroke="var(--chart-grid)" vertical={false} />;

function TooltipBox({ title, rows }) {
  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip-title">{title}</p>
      <dl>
        {rows.map(([label, value, swatch]) => (
          <div key={label} className="chart-tooltip-row">
            <dt>
              {swatch && <span className="swatch" style={{ background: swatch }} aria-hidden="true" />}
              {label}
            </dt>
            <dd className="num">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export function ChartFrame({ title, description, table, children }) {
  return (
    <figure className="chart-frame">
      <figcaption>
        <h3>{title}</h3>
        {description && <p className="muted">{description}</p>}
      </figcaption>
      {children}
      {table && (
        <details className="chart-table">
          <summary>View as table</summary>
          <div className="table-scroll">{table}</div>
        </details>
      )}
    </figure>
  );
}

function DataTable({ columns, rows }) {
  return (
    <table className="data-table">
      <thead>
        <tr>{columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>
            {row.map((cell, j) => (j === 0 ? <th key={j} scope="row">{cell}</th> : <td key={j} className="num">{cell}</td>))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Alerts per monitored hour, one bar per day/week/month. */
export function RateChart({ points, bucket, title = "Alerts per monitored hour" }) {
  const data = points.map((p) => ({ ...p, label: formatBucket(p.period, bucket) }));
  return (
    <ChartFrame
      title={title}
      description="Periods with under 6 minutes of monitoring have no bar."
      table={
        <DataTable
          columns={["Period", "Alerts", "Monitored", "Alerts per hour"]}
          rows={data.map((d) => [d.label, d.alerts, formatHours(d.monitored_hours), formatRate(d.alerts_per_hour)])}
        />
      }
    >
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }} barCategoryGap="20%">
          {GRID}
          <XAxis dataKey="label" {...AXIS} axisLine={{ stroke: "var(--rule-strong)" }} minTickGap={16} />
          <YAxis {...AXIS} axisLine={false} width={40} allowDecimals />
          <Tooltip
            cursor={{ fill: "var(--panel-sunk)" }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <TooltipBox
                  title={payload[0].payload.label}
                  rows={[
                    ["Alerts per hour", formatRate(payload[0].payload.alerts_per_hour)],
                    ["Alerts", payload[0].payload.alerts],
                    ["Monitored", formatHours(payload[0].payload.monitored_hours)],
                  ]}
                />
              ) : null
            }
          />
          <Bar dataKey="alerts_per_hour" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={36} />
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

/** Which posture issue triggered alerts: one horizontal bar per issue, labelled on the axis. */
export function IssueChart({ byIssue, title = "Alerts by issue" }) {
  const data = ISSUES.map((issue) => ({ ...issue, value: byIssue?.[issue.key] ?? 0 }));
  return (
    <ChartFrame
      title={title}
      table={<DataTable columns={["Issue", "Alerts"]} rows={data.map((d) => [d.label, d.value])} />}
    >
      <ResponsiveContainer width="100%" height={156}>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 40, left: 8, bottom: 0 }} barCategoryGap="28%">
          <XAxis type="number" hide allowDecimals={false} />
          <YAxis type="category" dataKey="label" {...AXIS} axisLine={false} width={128} />
          <Tooltip
            cursor={{ fill: "var(--panel-sunk)" }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <TooltipBox title={payload[0].payload.label} rows={[["Alerts", payload[0].payload.value]]} />
              ) : null
            }
          />
          <Bar
            dataKey="value"
            radius={[0, 4, 4, 0]}
            maxBarSize={22}
            label={{ position: "right", fill: "var(--graphite)", fontSize: 12 }}
          >
            {data.map((d) => <Cell key={d.key} fill={d.series} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

/** Alerts per monitored hour by hour of the day. */
export function HourlyChart({ hours }) {
  const data = hours.map((h) => ({ ...h, label: formatHour(h.hour) }));
  const monitored = data.filter((d) => d.monitored_hours > 0);
  return (
    <ChartFrame
      title="When posture slips"
      description="Alerts per monitored hour, by hour of the day."
      table={
        <DataTable
          columns={["Hour", "Alerts", "Monitored", "Alerts per hour"]}
          rows={monitored.map((d) => [d.label, d.alerts, formatHours(d.monitored_hours), formatRate(d.alerts_per_hour)])}
        />
      }
    >
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }} barCategoryGap="12%">
          {GRID}
          <XAxis dataKey="label" {...AXIS} axisLine={{ stroke: "var(--rule-strong)" }} interval={2} />
          <YAxis {...AXIS} axisLine={false} width={40} />
          <Tooltip
            cursor={{ fill: "var(--panel-sunk)" }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <TooltipBox
                  title={payload[0].payload.label}
                  rows={[
                    ["Alerts per hour", formatRate(payload[0].payload.alerts_per_hour)],
                    ["Monitored", formatHours(payload[0].payload.monitored_hours)],
                  ]}
                />
              ) : null
            }
          />
          <Bar dataKey="alerts_per_hour" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={20} />
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

/** Setups side by side: alerts per monitored hour, coloured by setup. */
export function SetupRateChart({ setups, colorFor }) {
  const data = setups.map((s) => ({ ...s, value: s.alerts_per_hour }));
  return (
    <ChartFrame
      title="Alerts per monitored hour"
      description="Lower is better. Setups with under 6 minutes of monitoring have no bar."
      table={
        <DataTable
          columns={["Setup", "Alerts per hour", "Alerts", "Monitored"]}
          rows={data.map((d) => [d.name, formatRate(d.value), d.alerts, formatHours(d.monitored_hours)])}
        />
      }
    >
      <ResponsiveContainer width="100%" height={Math.max(120, data.length * 44)}>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 48, left: 8, bottom: 0 }} barCategoryGap="28%">
          <XAxis type="number" hide />
          <YAxis type="category" dataKey="name" {...AXIS} axisLine={false} width={140} />
          <Tooltip
            cursor={{ fill: "var(--panel-sunk)" }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <TooltipBox
                  title={payload[0].payload.name}
                  rows={[
                    ["Alerts per hour", formatRate(payload[0].payload.value)],
                    ["Alerts", payload[0].payload.alerts],
                    ["Monitored", formatHours(payload[0].payload.monitored_hours)],
                  ]}
                />
              ) : null
            }
          />
          <Bar
            dataKey="value"
            radius={[0, 4, 4, 0]}
            maxBarSize={22}
            label={{ position: "right", fill: "var(--graphite)", fontSize: 12, formatter: (v) => formatRate(v) }}
          >
            {data.map((d) => <Cell key={d.setup_id} fill={colorFor(d.setup_id)} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

/** Rate over time, one line per setup, with a legend. */
export function TrendChart({ trends, bucket, colorFor }) {
  const keys = trends[0]?.points.map((p) => p.period) ?? [];
  const data = keys.map((period, i) => {
    const row = { period, label: formatBucket(period, bucket) };
    for (const t of trends) row[`s${t.setup_id}`] = t.points[i]?.alerts_per_hour ?? null;
    return row;
  });
  return (
    <ChartFrame
      title="Trend"
      description="Alerts per monitored hour over time."
      table={
        <DataTable
          columns={["Period", ...trends.map((t) => t.name)]}
          rows={data.map((row) => [row.label, ...trends.map((t) => formatRate(row[`s${t.setup_id}`]))])}
        />
      }
    >
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} margin={{ top: 8, right: 16, left: -8, bottom: 0 }}>
          {GRID}
          <XAxis dataKey="label" {...AXIS} axisLine={{ stroke: "var(--rule-strong)" }} minTickGap={24} />
          <YAxis {...AXIS} axisLine={false} width={40} />
          <Tooltip
            cursor={{ stroke: "var(--rule-strong)", strokeWidth: 1 }}
            content={({ active, payload, label }) =>
              active && payload?.length ? (
                <TooltipBox
                  title={label}
                  rows={trends.map((t) => [t.name, formatRate(payload[0].payload[`s${t.setup_id}`]), colorFor(t.setup_id)])}
                />
              ) : null
            }
          />
          <Legend iconType="plainline" wrapperStyle={{ fontSize: 13, color: "var(--graphite)" }} />
          {trends.map((t) => (
            <Line
              key={t.setup_id}
              type="monotone"
              dataKey={`s${t.setup_id}`}
              name={t.name}
              stroke={colorFor(t.setup_id)}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--panel)" }}
              connectNulls
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

