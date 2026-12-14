import { useEffect, useState } from "react";
import { apiFetch } from "../api/client";
import { Layout } from "../components/Layout";

interface DashboardSummary {
  active_clients: number;
  active_projects: number;
  draft_requirements_count: number;
  unpaid_invoices_count: number;
}

export function DashboardPage() {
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
        { key: "active-clients", label: "Active Clients", value: summary.active_clients },
        { key: "active-projects", label: "Active Projects", value: summary.active_projects },
        {
          key: "draft-requirements",
          label: "Draft Requirements",
          value: summary.draft_requirements_count,
        },
        {
          key: "unpaid-invoices",
          label: "Unpaid Invoices",
          value: summary.unpaid_invoices_count,
        },
      ]
    : [];

  return (
    <Layout>
      <h1>Dashboard</h1>
      {error && <p role="alert">{error}</p>}
      {!summary && !error && <p>Loading summary...</p>}
      {summary && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
            gap: "1rem",
            marginTop: "1rem",
          }}
        >
          {cards.map((card) => (
            <div
              key={card.key}
              data-testid={card.key}
              style={{
                border: "1px solid #e5e7eb",
                borderRadius: 8,
                padding: "1rem",
                background: "#f9fafb",
              }}
            >
              <div style={{ fontSize: "0.875rem", color: "#6b7280" }}>{card.label}</div>
              <div style={{ fontSize: "1.75rem", fontWeight: 700, marginTop: "0.25rem" }}>
                {card.value}
              </div>
            </div>
          ))}
        </div>
      )}
    </Layout>
  );
}
