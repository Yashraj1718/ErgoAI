import { NavLink, Outlet, useNavigate } from "react-router";
import { useAuth } from "../auth/AuthProvider.jsx";
import { Icon } from "./Icon.jsx";

const NAV = [
  { to: "/", label: "Overview", icon: "overview", end: true },
  { to: "/monitor", label: "Monitor", icon: "monitor" },
  { to: "/setups", label: "Setups", icon: "setups" },
  { to: "/compare", label: "Compare", icon: "compare" },
  { to: "/assistant", label: "Assistant", icon: "assistant" },
  { to: "/settings", label: "Settings", icon: "settings" },
];

export function Wordmark() {
  return (
    <span className="wordmark">
      <svg width="28" height="14" viewBox="0 0 28 14" aria-hidden="true">
        <rect x="0.75" y="0.75" width="26.5" height="12.5" rx="6.25" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <line x1="10" y1="2" x2="10" y2="12" stroke="currentColor" strokeWidth="1" />
        <line x1="18" y1="2" x2="18" y2="12" stroke="currentColor" strokeWidth="1" />
        <circle cx="14" cy="7" r="2.6" fill="var(--amber)" />
      </svg>
      ErgoAI
    </span>
  );
}

export function AppShell() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();

  const handleSignOut = async () => {
    await signOut();
    navigate("/login", { replace: true });
  };

  return (
    <div className="shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <aside className="rail">
        <div className="rail-top">
          <Wordmark />
        </div>
        <nav aria-label="Main">
          <ul className="nav">
            {NAV.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} end={item.end} className="nav-link">
                  <Icon name={item.icon} />
                  <span>{item.label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="rail-foot">
          <p className="rail-user" title={user?.email}>{user?.display_name}</p>
          <button type="button" className="button button-quiet button-small" onClick={handleSignOut}>
            <Icon name="signout" size={16} />
            Sign out
          </button>
        </div>
      </aside>
      <main id="main" className="main" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}
