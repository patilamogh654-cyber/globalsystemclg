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
      <h1>Audit Log</h1>
      {error && (
        <p role="alert" style={{ color: "#b91c1c" }}>
          {error}
        </p>
      )}
      <ul style={{ display: "grid", gap: "0.4rem", paddingLeft: "1.25rem" }}>
        {logs.map((log) => (
          <li key={log.id}>
            <code>{log.action}</code> — {log.entity_type} #{log.entity_id} (by employee #
            {log.actor_id})
          </li>
        ))}
      </ul>
    </Layout>
  );
}
