import { Navigate, Outlet, useLocation } from "react-router";
import { useAuth } from "./AuthProvider.jsx";

/** Route guard: signed-in users see the page; everyone else goes to sign-in. */
export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();

  if (status === "loading") {
    return (
      <div className="boot" role="status">
        <span className="visually-hidden">Checking your session</span>
      </div>
    );
  }
  if (status === "anonymous") {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <Outlet />;
}

/** The opposite guard for /login and /register. */
export function RedirectIfSignedIn() {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "authenticated") {
    return <Navigate to={location.state?.from ?? "/"} replace />;
  }
  return <Outlet />;
}
