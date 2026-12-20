import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { setupsApi } from "../api/client.js";
import { Icon } from "../components/Icon.jsx";
import { EmptyState, ErrorNote, Field, SkeletonBlock } from "../components/ui.jsx";
import { formatDate } from "../lib/format.js";
import { useApi } from "../lib/useApi.js";

function NewSetupForm({ onCreated, autoFocus }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (!name.trim()) {
      setErrors({ name: "Give the setup a name, like Office desk." });
      return;
    }
    setBusy(true);
    try {
      const setup = await setupsApi.create({ name: name.trim(), description: description.trim() || null });
      setName("");
      setDescription("");
      setErrors({});
      onCreated(setup);
    } catch (error) {
      setErrors({ ...error.fields, form: Object.keys(error.fields ?? {}).length ? undefined : error.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="panel new-setup" onSubmit={submit} noValidate>
      <h2>Add a setup</h2>
      <div className="new-setup-fields">
        <Field label="Name" error={errors.name}>
          {(a) => (
            <input {...a} value={name} maxLength={80} autoFocus={autoFocus} placeholder="Office desk"
              onChange={(e) => { setName(e.target.value); setErrors((x) => ({ ...x, name: undefined })); }} />
          )}
        </Field>
        <Field label="Notes (optional)" hint="Chair, monitor height, camera position…" error={errors.description}>
          {(a) => <input {...a} value={description} maxLength={500} onChange={(e) => setDescription(e.target.value)} />}
        </Field>
        <button type="submit" className="button button-primary" disabled={busy}>
          <Icon name="plus" size={16} /> {busy ? "Adding…" : "Add setup"}
        </button>
      </div>
      {errors.form && <p className="field-error" role="alert">{errors.form}</p>}
    </form>
  );
}

export function SetupsPage() {
  const [params] = useSearchParams();
  const welcome = params.get("welcome") === "1";
  const [showArchived, setShowArchived] = useState(false);
  const setups = useApi(() => setupsApi.list(showArchived), [showArchived]);

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Setups</h1>
          <p className="muted">Each place you sit gets its own calibration and its own numbers.</p>
        </div>
        <label className="toggle">
          <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
          Show archived
        </label>
      </header>

      {welcome && setups.data?.length === 0 && (
        <p className="note">Welcome. Start by adding the desk you're at now, then calibrate it.</p>
      )}

      <NewSetupForm autoFocus={welcome} onCreated={() => setups.reload()} />

      <ErrorNote error={setups.error} onRetry={setups.reload} />
      {setups.loading && !setups.data && <SkeletonBlock height={160} />}

      {setups.data && setups.data.length === 0 && (
        <EmptyState title="No setups yet">Add one above to start calibrating and monitoring.</EmptyState>
      )}

      {setups.data && setups.data.length > 0 && (
        <ul className="setup-list">
          {setups.data.map((s) => (
            <li key={s.id} className={`setup-row${s.archived ? " is-archived" : ""}`}>
              <div className="setup-row-main">
                <Link to={`/setups/${s.id}`} className="setup-name">{s.name}</Link>
                {s.description && <p className="muted small">{s.description}</p>}
              </div>
              <dl className="setup-facts">
                <div>
                  <dt>Calibration</dt>
                  <dd>{s.current_calibration ? `Version ${s.current_calibration.version}` : "Not calibrated"}</dd>
                </div>
                <div>
                  <dt>Last monitored</dt>
                  <dd>{s.last_monitored_at ? formatDate(s.last_monitored_at) : "Never"}</dd>
                </div>
              </dl>
              <div className="setup-row-actions">
                {s.archived ? (
                  <span className="tag">Archived</span>
                ) : (
                  <Link to={`/monitor?setup=${s.id}`} className="button button-secondary button-small">
                    {s.current_calibration ? "Monitor" : "Calibrate"}
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
