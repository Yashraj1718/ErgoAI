import { Link, Route, Routes } from "react-router";
import { RedirectIfSignedIn, RequireAuth } from "./auth/RequireAuth.jsx";
import { AppShell } from "./components/AppShell.jsx";
import { EmptyState } from "./components/ui.jsx";
import { AssistantPage } from "./pages/AssistantPage.jsx";
import { LoginPage, RegisterPage } from "./pages/AuthPages.jsx";
import { ComparePage } from "./pages/ComparePage.jsx";
import { MonitorPage } from "./pages/MonitorPage.jsx";
import { OverviewPage } from "./pages/OverviewPage.jsx";
import { SettingsPage } from "./pages/SettingsPage.jsx";
import { SetupDetailPage } from "./pages/SetupDetailPage.jsx";
import { SetupsPage } from "./pages/SetupsPage.jsx";

function NotFound() {
  return (
    <div className="page">
      <EmptyState title="This page doesn't exist" action={<Link to="/" className="button button-primary">Go to Overview</Link>}>
        The link may be out of date.
      </EmptyState>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route element={<RedirectIfSignedIn />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
      </Route>
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<OverviewPage />} />
          <Route path="monitor" element={<MonitorPage />} />
          <Route path="setups" element={<SetupsPage />} />
          <Route path="setups/:setupId" element={<SetupDetailPage />} />
          <Route path="compare" element={<ComparePage />} />
          <Route path="assistant" element={<AssistantPage />} />
          <Route path="assistant/:conversationId" element={<AssistantPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Route>
    </Routes>
  );
}
