import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const NAV_LINKS = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/clients", label: "Clients & Systems" },
  { to: "/projects", label: "Projects & Requirements" },
  { to: "/billing", label: "Billing" },
  { to: "/ai-help", label: "AI Help" },
  { to: "/audit-logs", label: "Audit Log" },
];

export function Layout({ children }: { children: ReactNode }) {
  const { token, user, logout } = useAuth();
  const location = useLocation();

  if (!token) {
    return <Navigate to="/login" replace />;
  }

  return (
    <div style={{ maxWidth: 960, margin: "2rem auto", padding: "0 1rem", fontFamily: "sans-serif" }}>
      <nav
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          borderBottom: "1px solid #e5e7eb",
          paddingBottom: "0.75rem",
          marginBottom: "1.5rem",
          gap: "1rem",
          flexWrap: "wrap",
        }}
      >
        <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
          {NAV_LINKS.map((link) => (
            <Link
              key={link.to}
              to={link.to}
              style={{
                textDecoration: "none",
                fontWeight: location.pathname === link.to ? 700 : 400,
                color: location.pathname === link.to ? "#111827" : "#4b5563",
              }}
            >
              {link.label}
            </Link>
          ))}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          {user && (
            <span style={{ fontSize: "0.875rem", color: "#374151" }}>
              {user.email} ({user.role})
            </span>
          )}
          <button type="button" onClick={logout}>
            Log out
          </button>
        </div>
      </nav>
      {children}
    </div>
  );
}
