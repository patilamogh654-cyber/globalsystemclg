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
      <h1>Billing</h1>
      {error && <p role="alert" style={{ color: "#b91c1c" }}>{error}</p>}

      <section style={{ marginTop: "1.5rem" }}>
        <h2>Subscriptions</h2>
        <ul>
          {subscriptions.map((sub) => (
            <li key={sub.id}>
              Subscription #{sub.id} — Client #{sub.client_id} | {sub.billing_unit} @ ₹{sub.rate}{" "}
              [{sub.status}]
            </li>
          ))}
        </ul>
      </section>

      <section style={{ marginTop: "2rem" }}>
        <h2>Invoices</h2>
        {canManageBilling && subscriptions.length > 0 && (
          <form
            onSubmit={handleGenerateInvoice}
            style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.75rem" }}
          >
            <select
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
              type="date"
              value={periodStart}
              onChange={(e) => setPeriodStart(e.target.value)}
              required
            />
            <input
              type="date"
              value={periodEnd}
              onChange={(e) => setPeriodEnd(e.target.value)}
              required
            />
            <button type="submit">Generate Invoice</button>
          </form>
        )}

        <ul>
          {invoices.map((inv) => (
            <li key={inv.id}>
              Invoice #{inv.id}: {inv.period_start} → {inv.period_end} | {inv.total_usage} units |{" "}
              {inv.total_amount} [{inv.status}]
            </li>
          ))}
        </ul>
      </section>

      <section style={{ marginTop: "2rem" }}>
        <h2>Usage Records ({usageRecords.length})</h2>
        <ul>
          {usageRecords.map((rec) => (
            <li key={rec.id}>
              {rec.recorded_date}: {rec.quantity} units (Sub #{rec.subscription_id})
            </li>
          ))}
        </ul>
      </section>
    </Layout>
  );
}
