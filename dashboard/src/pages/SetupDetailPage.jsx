import { useState } from "react";
import { Link, useParams } from "react-router";
import { setupsApi } from "../api/client.js";
import { AnalyticsPanel } from "../components/AnalyticsPanel.jsx";
import { TipCard } from "../components/TipCard.jsx";
import { BackLink, ErrorNote, Field, RangeTabs, SkeletonBlock } from "../components/ui.jsx";
import { formatDateTime, formatDegrees } from "../lib/format.js";
import { useApi } from "../lib/useApi.js";

function EditSetup({ setup, onSaved, onCancel }) {
  const [name, setName] = useState(setup.name);
  const [description, setDescription] = useState(setup.description ?? "");
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  const save = async (e) => {
    e.preventDefault();
    if (!name.trim()) return setErrors({ name: "A setup needs a name." });
    setBusy(true);
    try {
      onSaved(await setupsApi.update(setup.id, { name: name.trim(), description: description.trim() }));
    } catch (error) {
      setErrors({ ...error.fields, form: error.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="panel stack" onSubmit={save} noValidate>
      <Field label="Name" error={errors.name}>
        {(a) => <input {...a} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} autoFocus />}
      </Field>
      <Field label="Notes" error={errors.description}>
        {(a) => <input {...a} value={description} maxLength={500} onChange={(e) => setDescription(e.target.value)} />}
      </Field>
      {errors.form && !errors.name && <p className="field-error" role="alert">{errors.form}</p>}
      <div className="row">
        <button type="submit" className="button button-primary" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button>
        <button type="button" className="button button-quiet" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function CalibrationHistory({ setupId, archived, onRestored }) {
  const versions = useApi(() => setupsApi.calibrations(setupId), [setupId]);
  const [restoring, setRestoring] = useState(null);
  const [error, setError] = useState(null);

  const restore = async (calibration) => {
    setRestoring(calibration.id);
    setError(null);
    try {
      await setupsApi.restoreCalibration(setupId, calibration.id);
      versions.reload();
      onRestored();
    } catch (e) {
      setError(e);
    } finally {
      setRestoring(null);
    }
  };

  return (
    <section className="panel" aria-labelledby="history-title">
      <h2 id="history-title">Calibration history</h2>
      <p className="muted small">
        Recalibrating adds a new version; older versions stay, so past alerts keep the baseline they were measured against.
      </p>
      <ErrorNote error={versions.error || error} onRetry={versions.error ? versions.reload : undefined} />
      {versions.data && versions.data.length === 0 && <p className="muted">Not calibrated yet.</p>}
      {versions.data && versions.data.length > 0 && (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Version</th>
                <th scope="col">Created</th>
                <th scope="col">Shoulders</th>
                <th scope="col">Head</th>
                <th scope="col">Neck</th>
                <th scope="col">Frames</th>
                <th scope="col"><span className="visually-hidden">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {versions.data.map((v) => (
                <tr key={v.id}>
                  <th scope="row">
                    {v.version}
                    {v.is_current && <span className="tag tag-aligned">Current</span>}
                    {v.restored_from_version && <span className="muted small"> from v{v.restored_from_version}</span>}
                  </th>
                  <td>{formatDateTime(v.created_at)}</td>
                  <td className="num">{formatDegrees(v.shoulder_tilt)}</td>
                  <td className="num">{formatDegrees(v.head_tilt)}</td>
                  <td className="num">{formatDegrees(v.neck_inclination)}</td>
                  <td className="num">{v.sample_count}</td>
                  <td>
                    {!v.is_current && !archived && (
                      <button type="button" className="button button-quiet button-small"
                        disabled={restoring !== null} onClick={() => restore(v)}>
                        {restoring === v.id ? "Restoring…" : `Use version ${v.version}`}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function SetupDetailPage() {
  const { setupId } = useParams();
  const id = Number(setupId);
  const setup = useApi(() => setupsApi.get(id), [id]);
  const [days, setDays] = useState(30);
  const [editing, setEditing] = useState(false);
  const [archiveError, setArchiveError] = useState(null);

  if (setup.loading && !setup.data) return <div className="page"><SkeletonBlock height={320} /></div>;
  if (setup.error && !setup.data) {
    return (
      <div className="page">
        <BackLink to="/setups">Setups</BackLink>
        <ErrorNote error={setup.error} onRetry={setup.error.status === 404 ? undefined : setup.reload} />
      </div>
    );
  }

  const s = setup.data;
  const toggleArchive = async () => {
    setArchiveError(null);
    try {
      setup.setData(s.archived ? await setupsApi.unarchive(s.id) : await setupsApi.archive(s.id));
    } catch (error) {
      setArchiveError(error);
    }
  };

  return (
    <div className="page">
      <BackLink to="/setups">Setups</BackLink>
      {editing ? (
        <EditSetup setup={s} onCancel={() => setEditing(false)}
          onSaved={(updated) => { setup.setData(updated); setEditing(false); }} />
      ) : (
        <header className="page-head">
          <div>
            <h1>{s.name}{s.archived && <span className="tag">Archived</span>}</h1>
            {s.description && <p className="muted">{s.description}</p>}
          </div>
          <div className="page-actions">
            {!s.archived && (
              <>
                <Link to={`/monitor?setup=${s.id}`} className="button button-primary">
                  {s.current_calibration ? "Monitor" : "Calibrate"}
                </Link>
                {s.current_calibration && (
                  <Link to={`/monitor?setup=${s.id}&calibrate=1`} className="button button-secondary">Recalibrate</Link>
                )}
              </>
            )}
            <button type="button" className="button button-quiet" onClick={() => setEditing(true)}>Rename</button>
            <button type="button" className="button button-quiet" onClick={toggleArchive}>
              {s.archived ? "Unarchive" : "Archive"}
            </button>
          </div>
        </header>
      )}
      <ErrorNote error={archiveError} />

      <div className="section-head">
        <h2>How this setup is doing</h2>
        <RangeTabs value={days} onChange={setDays} />
      </div>
      <div className="overview-layout">
        <AnalyticsPanel days={days} setupId={s.id} />
        <TipCard setupId={s.id} />
      </div>

      <CalibrationHistory setupId={s.id} archived={s.archived} onRestored={setup.reload} />
    </div>
  );
}
