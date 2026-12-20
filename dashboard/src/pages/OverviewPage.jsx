import { useState } from "react";
import { Link } from "react-router";
import { setupsApi } from "../api/client.js";
import { useAuth } from "../auth/AuthProvider.jsx";
import { AnalyticsPanel } from "../components/AnalyticsPanel.jsx";
import { TipCard } from "../components/TipCard.jsx";
import { EmptyState, ErrorNote, RangeTabs, SkeletonBlock } from "../components/ui.jsx";
import { useApi } from "../lib/useApi.js";

export function OverviewPage() {
  const { user } = useAuth();
  const [days, setDays] = useState(7);
  const setups = useApi(() => setupsApi.list(), []);

  if (setups.loading && !setups.data) return <div className="page"><SkeletonBlock height={320} /></div>;
  if (setups.error) return <div className="page"><ErrorNote error={setups.error} onRetry={setups.reload} /></div>;

  if (!setups.data.length) {
    return (
      <div className="page">
        <header className="page-head"><h1>Hello, {user.display_name}</h1></header>
        <EmptyState
          title="Add your first workstation"
          action={<Link to="/setups" className="button button-primary">Add a setup</Link>}
        >
          A setup is one place you sit, like your office desk or a laptop at home. Each one gets its own calibration.
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Overview</h1>
          <p className="muted">
            {setups.data.length === 1 ? "Your one setup." : `All ${setups.data.length} setups combined.`}
          </p>
        </div>
        <div className="page-actions">
          <RangeTabs value={days} onChange={setDays} />
          <Link to="/monitor" className="button button-primary">Start monitoring</Link>
        </div>
      </header>
      <div className="overview-layout">
        <AnalyticsPanel days={days} />
        <TipCard />
      </div>
    </div>
  );
}
