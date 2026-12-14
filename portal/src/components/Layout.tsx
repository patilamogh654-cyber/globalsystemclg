import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const NAV_LINKS = [
  { to: "/dashboard", label: "Dashboard", adminOnly: false },
  { to: "/clients", label: "Clients & Systems", adminOnly: false },
  { to: "/projects", label: "Projects & Requirements", adminOnly: false },
  { to: "/billing", label: "Billing", adminOnly: false },
  { to: "/ai-help", label: "AI Help", adminOnly: false },
  { to: "/audit-logs", label: "Audit Log", adminOnly: true },
];

export function Layout({ children }: { children: ReactNode }) {
  const { token, user, logout } = useAuth();
  const location = useLocation();

  if (!token) {
    return <Navigate to="/login" replace />;
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/dashboard" className="brand">
            <span className="brand-mark">GS</span>
            <span>Global System</span>
          </Link>
          <nav className="nav-links" aria-label="Primary">
            {NAV_LINKS.filter((link) => !link.adminOnly || user?.role === "Admin").map((link) => (
              <Link
                key={link.to}
                to={link.to}
                className={`nav-link${location.pathname === link.to ? " active" : ""}`}
              >
                {link.label}
              </Link>
            ))}
          </nav>
          <div className="user-bar">
            {user && (
              <>
                <span className="user-meta">{user.email}</span>
                <span className="badge badge-primary">{user.role}</span>
              </>
            )}
            <button type="button" className="btn btn-sm" onClick={logout}>
              Log out
            </button>
          </div>
        </div>
      </header>
      <main className="page-container">{children}</main>
    </div>
  );
}
