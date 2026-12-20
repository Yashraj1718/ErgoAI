import { useMemo, useState } from "react";
import { authApi } from "../api/client.js";
import { useAuth } from "../auth/AuthProvider.jsx";
import { Field } from "../components/ui.jsx";

function timeZones(current) {
  let zones = [];
  try {
    zones = Intl.supportedValuesOf("timeZone");
  } catch {
    zones = [];
  }
  if (!zones.includes(current)) zones = [current, ...zones];
  if (!zones.includes("UTC")) zones = ["UTC", ...zones];
  return zones;
}

function ProfileForm() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user.display_name);
  const [timezone, setTimezone] = useState(user.timezone);
  const [state, setState] = useState({ busy: false, errors: {}, saved: false });
  const zones = useMemo(() => timeZones(user.timezone), [user.timezone]);

  const save = async (e) => {
    e.preventDefault();
    if (!name.trim()) return setState({ busy: false, errors: { display_name: "Enter a name." }, saved: false });
    setState({ busy: true, errors: {}, saved: false });
    try {
      setUser(await authApi.updateProfile({ display_name: name.trim(), timezone }));
      setState({ busy: false, errors: {}, saved: true });
    } catch (error) {
      setState({ busy: false, errors: { ...error.fields, form: error.message }, saved: false });
    }
  };

  return (
    <form className="panel stack" onSubmit={save} noValidate>
      <h2>Profile</h2>
      <Field label="Name" error={state.errors.display_name}>
        {(a) => <input {...a} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} autoComplete="name" />}
      </Field>
      <Field label="Email">
        {(a) => <input {...a} value={user.email} readOnly />}
      </Field>
      <Field label="Time zone" hint="Daily and hourly charts follow this zone." error={state.errors.timezone}>
        {(a) => (
          <select {...a} value={timezone} onChange={(e) => setTimezone(e.target.value)}>
            {zones.map((z) => <option key={z} value={z}>{z.replaceAll("_", " ")}</option>)}
          </select>
        )}
      </Field>
      <div className="row">
        <button type="submit" className="button button-primary" disabled={state.busy}>
          {state.busy ? "Saving…" : "Save profile"}
        </button>
        {state.saved && <span className="note-inline" role="status">Profile saved.</span>}
      </div>
    </form>
  );
}

function PasswordForm() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [state, setState] = useState({ busy: false, errors: {}, saved: false });

  const save = async (e) => {
    e.preventDefault();
    const errors = {};
    if (!current) errors.current_password = "Enter your current password.";
    if (next.length < 12) errors.new_password = "Use at least 12 characters.";
    if (Object.keys(errors).length) return setState({ busy: false, errors, saved: false });
    setState({ busy: true, errors: {}, saved: false });
    try {
      await authApi.changePassword({ current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setState({ busy: false, errors: {}, saved: true });
    } catch (error) {
      setState({ busy: false, errors: error.fields ?? { form: error.message }, saved: false });
    }
  };

  return (
    <form className="panel stack" onSubmit={save} noValidate>
      <h2>Password</h2>
      <p className="muted small">Changing it signs you out on every other device.</p>
      <Field label="Current password" error={state.errors.current_password}>
        {(a) => <input {...a} type="password" value={current} autoComplete="current-password" onChange={(e) => setCurrent(e.target.value)} />}
      </Field>
      <Field label="New password" hint="At least 12 characters." error={state.errors.new_password}>
        {(a) => <input {...a} type="password" value={next} maxLength={128} autoComplete="new-password" onChange={(e) => setNext(e.target.value)} />}
      </Field>
      {state.errors.form && <p className="field-error" role="alert">{state.errors.form}</p>}
      <div className="row">
        <button type="submit" className="button button-primary" disabled={state.busy}>
          {state.busy ? "Changing…" : "Change password"}
        </button>
        {state.saved && <span className="note-inline" role="status">Password changed. Other devices are signed out.</span>}
      </div>
    </form>
  );
}

function SessionsPanel() {
  const { signOut } = useAuth();
  const [result, setResult] = useState(null);
  const signOutOthers = async () => {
    try {
      const { revoked } = await authApi.revokeOtherSessions();
      setResult(revoked === 0 ? "No other devices were signed in." : `Signed out ${revoked} other ${revoked === 1 ? "device" : "devices"}.`);
    } catch (error) {
      setResult(error.message);
    }
  };
  return (
    <section className="panel stack">
      <h2>Devices</h2>
      <p className="muted small">Signed in somewhere you no longer use? End those sessions here.</p>
      <div className="row">
        <button type="button" className="button button-secondary" onClick={signOutOthers}>Sign out other devices</button>
        <button type="button" className="button button-quiet" onClick={signOut}>Sign out of this device</button>
        {result && <span className="note-inline" role="status">{result}</span>}
      </div>
    </section>
  );
}

function DeleteAccount() {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const remove = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await authApi.deleteAccount(password);
      window.location.assign("/register"); // full reload clears every bit of in-memory state
    } catch (err) {
      setError(err.fields?.password ?? err.message);
      setBusy(false);
    }
  };

  return (
    <section className="panel panel-danger stack">
      <h2>Delete account</h2>
      <p className="muted small">
        Permanently deletes your account, setups, calibrations, monitoring history and conversations. This can't be undone.
      </p>
      {!open ? (
        <div><button type="button" className="button button-danger-quiet" onClick={() => setOpen(true)}>Delete my account…</button></div>
      ) : (
        <form className="stack" onSubmit={remove} noValidate>
          <Field label="Enter your password to confirm" error={error}>
            {(a) => <input {...a} type="password" value={password} autoComplete="current-password" autoFocus onChange={(e) => setPassword(e.target.value)} />}
          </Field>
          <div className="row">
            <button type="submit" className="button button-danger" disabled={busy || !password}>
              {busy ? "Deleting…" : "Delete account and all data"}
            </button>
            <button type="button" className="button button-quiet" onClick={() => { setOpen(false); setPassword(""); setError(null); }}>
              Keep my account
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

export function SettingsPage() {
  return (
    <div className="page settings-page">
      <header className="page-head"><h1>Settings</h1></header>
      <ProfileForm />
      <PasswordForm />
      <SessionsPanel />
      <DeleteAccount />
    </div>
  );
}
