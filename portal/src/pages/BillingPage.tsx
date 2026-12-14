import { useEffect, useState, type FormEvent } from "react";
import { apiFetch } from "../api/client";
import { Layout } from "../components/Layout";
import { useAuth } from "../context/AuthContext";

interface Subscription {
  id: number;
  client_id: number;
  billing_unit: string;
  rate: number;
  status: string;
}

interface UsageRecord {
  id: number;
  subscription_id: number;
  quantity: number;
  recorded_date: string;
}

interface Invoice {
  id: number;
  client_id: number;
  subscription_id: number;
  period_start: string;
  period_end: string;
  total_usage: number;
  total_amount: number;
  status: string;
}

function invoiceBadgeClass(status: string): string {
  if (status === "paid") return "badge badge-success";
  if (status === "overdue") return "badge badge-danger";
  if (status === "sent") return "badge badge-info";
  return "badge badge-warning";
}

export function BillingPage() {
  const { user } = useAuth();
  const canManageBilling = user?.role === "Finance" || user?.role === "Admin";

  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [usageRecords, setUsageRecords] = useState<UsageRecord[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [subscriptionId, setSubscriptionId] = useState<number>(0);
  const [periodStart, setPeriodStart] = useState("2026-12-01");
  const [periodEnd, setPeriodEnd] = useState("2026-12-31");

  async function loadData() {
    try {
      const [subsData, usageData, invoicesData] = await Promise.all([
        apiFetch<Subscription[]>("/subscriptions"),
        apiFetch<UsageRecord[]>("/usage-records"),
        apiFetch<Invoice[]>("/invoices"),
      ]);
      setSubscriptions(subsData);
      setUsageRecords(usageData);
      setInvoices(invoicesData);
      if (subsData.length > 0 && subscriptionId === 0) {
        setSubscriptionId(subsData[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load billing data");
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function handleGenerateInvoice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    try {
      await apiFetch<Invoice>("/invoices/generate", {
        method: "POST",
        body: JSON.stringify({
          subscription_id: subscriptionId,
          period_start: periodStart,
          period_end: periodEnd,
        }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate invoice");
    }
  }

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Billing</h1>
          <p className="page-subtitle">
            Client subscriptions, metered usage records, and generated invoices
          </p>
        </div>
      </div>

      {error && <p role="alert" className="alert-error">{error}</p>}

      <section className="card">
        <h2>Subscriptions ({subscriptions.length})</h2>
        <ul className="list-clean" style={{ marginTop: "0.75rem" }}>
          {subscriptions.map((sub) => (
            <li key={sub.id} className="list-item">
              <div>
                <strong>Subscription #{sub.id}</strong> — Client #{sub.client_id}
                <div style={{ fontSize: "0.82rem", color: "var(--text-subtle)" }}>
                  {sub.billing_unit} @ ₹{sub.rate} per unit
                </div>
              </div>
              <span className="badge badge-success">{sub.status}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <div className="page-header" style={{ marginBottom: "0.9rem" }}>
          <h2>Invoices ({invoices.length})</h2>
          {canManageBilling && subscriptions.length > 0 && (
            <form onSubmit={handleGenerateInvoice} className="form-row">
              <select
                className="select"
                value={subscriptionId}
                onChange={(e) => setSubscriptionId(Number(e.target.value))}
              >
                {subscriptions.map((s) => (
                  <option key={s.id} value={s.id}>
                    Sub #{s.id} ({s.billing_unit})
                  </option>
                ))}
              </select>
              <input
                className="input"
                type="date"
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
                required
              />
              <input
                className="input"
                type="date"
                value={periodEnd}
                onChange={(e) => setPeriodEnd(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-primary btn-sm">
                Generate Invoice
              </button>
            </form>
          )}
        </div>

        <ul className="list-clean">
          {invoices.map((inv) => (
            <li key={inv.id} className="list-item">
              <div>
                <strong>Invoice #{inv.id}</strong> · {inv.period_start} → {inv.period_end}
                <div style={{ fontSize: "0.82rem", color: "var(--text-subtle)" }}>
                  {inv.total_usage.toLocaleString()} units · ₹{inv.total_amount.toLocaleString()}
                </div>
              </div>
              <span className={invoiceBadgeClass(inv.status)}>{inv.status}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <h2>Usage Records ({usageRecords.length})</h2>
        <div className="table-wrap" style={{ marginTop: "0.75rem" }}>
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Subscription</th>
                <th>Quantity</th>
              </tr>
            </thead>
            <tbody>
              {usageRecords.map((rec) => (
                <tr key={rec.id}>
                  <td>{rec.recorded_date}</td>
                  <td>Sub #{rec.subscription_id}</td>
                  <td>{rec.quantity.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </Layout>
  );
}
