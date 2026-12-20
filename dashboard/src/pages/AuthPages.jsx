import { useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useAuth } from "../auth/AuthProvider.jsx";
import { Wordmark } from "../components/AppShell.jsx";
import { Field } from "../components/ui.jsx";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function AuthLayout({ title, children, footer }) {
  return (
    <div className="auth">
      <div className="auth-side" aria-hidden="true">
        <Wordmark />
        <svg className="auth-figure" viewBox="0 0 240 240">
          <line x1="120" y1="12" x2="120" y2="228" className="auth-plumb" />
          <circle cx="120" cy="64" r="26" className="auth-head" />
          <line x1="62" y1="128" x2="178" y2="128" className="auth-shoulders" />
          <line x1="120" y1="128" x2="120" y2="90" className="auth-neck" />
          <circle cx="120" cy="12" r="4" className="auth-bob" />
        </svg>
        <p>Posture is checked on your device. Video never leaves your browser.</p>
      </div>
      <main className="auth-main">
        <div className="auth-card">
          <h1>{title}</h1>
          {children}
          <p className="auth-footer">{footer}</p>
        </div>
      </main>
    </div>
  );
}

function useForm(initial, validate) {
  const [values, setValues] = useState(initial);
  const [touched, setTouched] = useState({});
  const [serverErrors, setServerErrors] = useState({});
  const clientErrors = useMemo(() => validate(values), [values, validate]);

  const bind = (name) => ({
    name,
    value: values[name],
    onChange: (e) => {
      setValues((v) => ({ ...v, [name]: e.target.value }));
      setServerErrors((s) => ({ ...s, [name]: undefined })); // clear as soon as they edit
    },
    onBlur: () => setTouched((t) => ({ ...t, [name]: true })),
  });
  const errorFor = (name) => serverErrors[name] ?? (touched[name] ? clientErrors[name] : undefined);
  const touchAll = () => setTouched(Object.fromEntries(Object.keys(values).map((k) => [k, true])));
  return { values, bind, errorFor, clientErrors, setServerErrors, touchAll };
}

const validateLogin = (v) => ({
  email: EMAIL_RE.test(v.email.trim()) ? undefined : "Enter your email address, like name@example.com.",
  password: v.password ? undefined : "Enter your password.",
});

export function LoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const form = useForm({ email: "", password: "" }, validateLogin);
  const [formError, setFormError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    form.touchAll();
    if (Object.values(form.clientErrors).some(Boolean)) return;
    setBusy(true);
    setFormError(null);
    try {
      await signIn({ email: form.values.email.trim(), password: form.values.password });
      navigate(location.state?.from ?? "/", { replace: true });
    } catch (error) {
      setFormError(error.message);
      form.setServerErrors(error.fields ?? {});
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title="Sign in" footer={<>New to ErgoAI? <Link to="/register">Create an account</Link></>}>
      <form onSubmit={submit} noValidate className="stack">
        <Field label="Email" error={form.errorFor("email")}>
          {(a) => <input {...a} {...form.bind("email")} type="email" autoComplete="email" inputMode="email" />}
        </Field>
        <Field label="Password" error={form.errorFor("password")}>
          {(a) => <input {...a} {...form.bind("password")} type="password" autoComplete="current-password" />}
        </Field>
        {formError && <p className="note note-error" role="alert">{formError}</p>}
        <button type="submit" className="button button-primary button-block" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </AuthLayout>
  );
}

const guessTimeZone = () => {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
};

const validateRegister = (v) => ({
  display_name: v.display_name.trim() ? undefined : "Enter the name to show in the app.",
  email: EMAIL_RE.test(v.email.trim()) ? undefined : "Enter an email address, like name@example.com.",
  password: v.password.length >= 12 ? undefined : "Use at least 12 characters. A short phrase works well.",
});

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const form = useForm({ display_name: "", email: "", password: "" }, validateRegister);
  const [formError, setFormError] = useState(null);
  const [busy, setBusy] = useState(false);
  const timezone = useMemo(guessTimeZone, []);

  const submit = async (e) => {
    e.preventDefault();
    form.touchAll();
    if (Object.values(form.clientErrors).some(Boolean)) return;
    setBusy(true);
    setFormError(null);
    try {
      await register({
        display_name: form.values.display_name.trim(),
        email: form.values.email.trim(),
        password: form.values.password,
        timezone,
      });
      navigate("/setups?welcome=1", { replace: true });
    } catch (error) {
      form.setServerErrors(error.fields ?? {});
      if (!Object.keys(error.fields ?? {}).length) setFormError(error.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title="Create your account" footer={<>Already have an account? <Link to="/login">Sign in</Link></>}>
      <form onSubmit={submit} noValidate className="stack">
        <Field label="Name" error={form.errorFor("display_name")}>
          {(a) => <input {...a} {...form.bind("display_name")} autoComplete="name" maxLength={80} />}
        </Field>
        <Field label="Email" error={form.errorFor("email")}>
          {(a) => <input {...a} {...form.bind("email")} type="email" autoComplete="email" inputMode="email" />}
        </Field>
        <Field label="Password" hint="At least 12 characters. A phrase of a few words is strong and easy to remember."
          error={form.errorFor("password")}>
          {(a) => <input {...a} {...form.bind("password")} type="password" autoComplete="new-password" maxLength={128} />}
        </Field>
        <p className="muted small">Time zone: {timezone}. Daily charts follow your local days; change it later in Settings.</p>
        {formError && <p className="note note-error" role="alert">{formError}</p>}
        <button type="submit" className="button button-primary button-block" disabled={busy}>
          {busy ? "Creating account…" : "Create account"}
        </button>
      </form>
    </AuthLayout>
  );
}
