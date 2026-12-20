import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { analyticsApi, setupsApi } from "../api/client.js";
import { SetupRateChart, TrendChart } from "../components/charts.jsx";
import { EmptyState, ErrorNote, RangeTabs, SkeletonBlock } from "../components/ui.jsx";
import { formatHours, formatRate, issueLabel, seriesColor } from "../lib/format.js";
import { useApi } from "../lib/useApi.js";

const MAX_SETUPS = 6;

export function ComparePage() {
  const setups = useApi(() => setupsApi.list(true), []);
  const [chosen, setChosen] = useState([]);
  const [days, setDays] = useState(30);

  // Colour follows the setup: its position among ALL the user's setups by id,
  // so a setup keeps its colour whichever others are selected.
  const colorFor = useMemo(() => {
    const ids = (setups.data ?? []).map((s) => s.id).sort((a, b) => a - b);
    return (id) => seriesColor(ids.indexOf(id));
  }, [setups.data]);

  useEffect(() => {
    if (setups.data && chosen.length === 0) {
      setChosen(setups.data.filter((s) => !s.archived).slice(0, 3).map((s) => s.id));
    }
  }, [setups.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const ready = chosen.length >= 2;
  const comparison = useApi(
    () => (ready ? analyticsApi.compare(chosen, days) : Promise.resolve(null)),
    [chosen.join(","), days, ready],
  );

  const toggle = (id) =>
    setChosen((list) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id].slice(0, MAX_SETUPS)));

  if (setups.loading && !setups.data) return <div className="page"><SkeletonBlock height={360} /></div>;
  if (setups.error && !setups.data) return <div className="page"><ErrorNote error={setups.error} onRetry={setups.reload} /></div>;

  if ((setups.data ?? []).length < 2) {
    return (
      <div className="page">
        <header className="page-head"><h1>Compare setups</h1></header>
        <EmptyState title="Comparing needs two setups"
          action={<Link to="/setups" className="button button-primary">Add a setup</Link>}>
          Monitor at a second desk to see which one treats your posture better.
        </EmptyState>
      </div>
    );
  }

  const data = comparison.data;
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Compare setups</h1>
          <p className="muted">Rates are per monitored hour, so a desk you use more doesn't look worse.</p>
        </div>
        <RangeTabs value={days} onChange={setDays} options={[7, 30, 90, 365]} />
      </header>

      <fieldset className="panel picker">
        <legend>Setups to compare <span className="muted">(2 to {MAX_SETUPS})</span></legend>
        <div className="picker-options">
          {setups.data.map((s) => {
            const checked = chosen.includes(s.id);
            return (
              <label key={s.id} className={`chip${checked ? " is-checked" : ""}`}>
                <input type="checkbox" checked={checked} onChange={() => toggle(s.id)}
                  disabled={!checked && chosen.length >= MAX_SETUPS} />
                <span className="swatch" style={{ background: colorFor(s.id) }} aria-hidden="true" />
                {s.name}{s.archived && <span className="muted"> (archived)</span>}
              </label>
            );
          })}
        </div>
      </fieldset>

      {!ready && <p className="note">Choose at least two setups.</p>}
      <ErrorNote error={comparison.error} onRetry={comparison.reload} />
      {ready && !data && !comparison.error && <SkeletonBlock height={300} />}

      {ready && data && (
        <div className="compare-grid" aria-busy={comparison.loading}>
          <SetupRateChart setups={data.setups} colorFor={colorFor} />
          <TrendChart trends={data.trends} bucket={data.bucket} colorFor={colorFor} />

          <section className="panel">
            <h3>Issue mix</h3>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Setup</th>
                    <th scope="col">Shoulders</th>
                    <th scope="col">Head</th>
                    <th scope="col">Neck</th>
                    <th scope="col">Most common</th>
                  </tr>
                </thead>
                <tbody>
                  {data.setups.map((s) => (
                    <tr key={s.setup_id}>
                      <th scope="row">
                        <span className="swatch" style={{ background: colorFor(s.setup_id) }} aria-hidden="true" />
                        {s.name}
                      </th>
                      <td className="num">{s.by_issue.shoulder}</td>
                      <td className="num">{s.by_issue.head}</td>
                      <td className="num">{s.by_issue.neck}</td>
                      <td>{issueLabel(s.dominant_issue)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel">
            <h3>By calibration version</h3>
            <p className="muted small">Did recalibrating help? Each row is one baseline of one setup.</p>
            {data.calibration_versions.length === 0 ? (
              <p className="muted">No monitoring in this period.</p>
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">Setup</th>
                      <th scope="col">Version</th>
                      <th scope="col">Monitored</th>
                      <th scope="col">Alerts</th>
                      <th scope="col">Alerts per hour</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.calibration_versions.map((v) => (
                      <tr key={`${v.setup_id}-${v.version}`}>
                        <th scope="row">{v.name}</th>
                        <td className="num">{v.version}</td>
                        <td className="num">{formatHours(v.monitored_hours)}</td>
                        <td className="num">{v.alerts}</td>
                        <td className="num">{formatRate(v.alerts_per_hour)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
