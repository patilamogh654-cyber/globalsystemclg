import { useEffect, useState } from "react";
import { apiFetch } from "../api/client";
import { Layout } from "../components/Layout";

interface AuditLogEntry {
  id: number;
  actor_id: number;
  action: string;
  entity_type: string;
  entity_id: number;
  created_at: string;
}

export function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<AuditLogEntry[]>("/audit-logs")
      .then(setLogs)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load audit logs"),
      );
  }, []);

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Audit Log</h1>
          <p className="page-subtitle">
            Immutable record of every write operation and approval decision
          </p>
        </div>
      </div>

      {error && <p role="alert" className="alert-error">{error}</p>}

      <section className="card">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Action</th>
                <th>Entity</th>
                <th>Actor</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((log) => (
                <tr key={log.id}>
                  <td>
                    <span className="badge badge-primary" style={{ textTransform: "none" }}>
                      {log.action}
                    </span>
                  </td>
                  <td>
                    {log.entity_type} #{log.entity_id}
                  </td>
                  <td>Employee #{log.actor_id}</td>
                  <td style={{ color: "var(--text-subtle)" }}>
                    {new Date(log.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
              {logs.length === 0 && !error && (
                <tr>
                  <td colSpan={4} style={{ color: "var(--text-subtle)" }}>
                    No audit log entries recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </Layout>
  );
}
