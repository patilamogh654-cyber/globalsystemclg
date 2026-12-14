import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch } from "../api/client";
import { Layout } from "../components/Layout";
import { useAuth } from "../context/AuthContext";

interface DashboardSummary {
  active_clients: number;
  active_projects: number;
  draft_requirements_count: number;
  unpaid_invoices_count: number;
}

export function DashboardPage() {
  const { user } = useAuth();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiFetch<DashboardSummary>("/dashboard/summary")
      .then((data) => {
        if (!cancelled) {
          setSummary(data);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load summary");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const cards = summary
    ? [
        { key: "active-clients", label: "Active Clients", value: summary.active_clients, to: "/clients" },
        { key: "active-projects", label: "Active Projects", value: summary.active_projects, to: "/projects" },
        {
          key: "draft-requirements",
          label: "Draft Requirements",
          value: summary.draft_requirements_count,
          to: "/projects",
        },
        {
          key: "unpaid-invoices",
          label: "Unpaid Invoices",
          value: summary.unpaid_invoices_count,
          to: "/billing",
        },
      ]
    : [];

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Dashboard</h1>
          <p className="page-subtitle">
            Operations overview{user ? ` · Signed in as ${user.role}` : ""}
          </p>
        </div>
      </div>

      {error && <p role="alert" className="alert-error">{error}</p>}
      {!summary && !error && <p className="page-subtitle">Loading summary...</p>}
      {summary && (
        <div className="grid-cards">
          {cards.map((card) => (
            <Link key={card.key} to={card.to} style={{ textDecoration: "none" }}>
              <div className="stat-card" data-testid={card.key}>
                <div className="stat-label">{card.label}</div>
                <div className="stat-value">{card.value}</div>
              </div>
            </Link>
          ))}
        </div>
      )}

      <section className="card" style={{ marginTop: "1.5rem" }}>
        <h2>Quick Actions</h2>
        <div className="form-row" style={{ marginTop: "0.75rem" }}>
          <Link to="/clients" className="btn">Manage Clients</Link>
          <Link to="/projects" className="btn">Review Requirements</Link>
          <Link to="/billing" className="btn">Manage Invoices</Link>
          <Link to="/ai-help" className="btn btn-primary">Open Assistant</Link>
        </div>
      </section>
    </Layout>
  );
}
