import { useEffect, useState, type FormEvent } from "react";
import { apiFetch } from "../api/client";
import { Layout } from "../components/Layout";
import { useAuth } from "../context/AuthContext";

interface Client {
  id: number;
  name: string;
  contact_name: string;
  contact_email: string;
  status: string;
}

interface ClientSystem {
  id: number;
  client_id: number;
  name: string;
  type: string;
  status: string;
}

export function ClientsPage() {
  const { user } = useAuth();
  const canManage = user?.role === "Admin" || user?.role === "PM";

  const [clients, setClients] = useState<Client[]>([]);
  const [systems, setSystems] = useState<ClientSystem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [clientName, setClientName] = useState("");
  const [contactName, setContactName] = useState("");
  const [contactEmail, setContactEmail] = useState("");

  const [systemClientId, setSystemClientId] = useState<number>(0);
  const [systemName, setSystemName] = useState("");
  const [systemType, setSystemType] = useState("ERP");

  async function loadData() {
    try {
      const [clientsData, systemsData] = await Promise.all([
        apiFetch<Client[]>("/clients"),
        apiFetch<ClientSystem[]>("/client-systems"),
      ]);
      setClients(clientsData);
      setSystems(systemsData);
      if (clientsData.length > 0 && systemClientId === 0) {
        setSystemClientId(clientsData[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load clients");
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function handleCreateClient(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    try {
      await apiFetch<Client>("/clients", {
        method: "POST",
        body: JSON.stringify({
          name: clientName,
          contact_name: contactName,
          contact_email: contactEmail,
        }),
      });
      setClientName("");
      setContactName("");
      setContactEmail("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create client");
    }
  }

  async function handleCreateSystem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    try {
      await apiFetch<ClientSystem>("/client-systems", {
        method: "POST",
        body: JSON.stringify({
          client_id: systemClientId,
          name: systemName,
          type: systemType,
        }),
      });
      setSystemName("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create system");
    }
  }

  const clientNameById = new Map(clients.map((c) => [c.id, c.name]));

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Clients & Systems</h1>
          <p className="page-subtitle">
            Client organizations and the software systems Global System manages for them
          </p>
        </div>
      </div>

      {error && <p role="alert" className="alert-error">{error}</p>}

      <div className="grid-2">
        <section className="card">
          <h2>Clients ({clients.length})</h2>
          <ul className="list-clean" style={{ marginTop: "0.75rem" }}>
            {clients.map((client) => (
              <li key={client.id} className="list-item">
                <div>
                  <strong>{client.name}</strong>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-subtle)" }}>
                    {client.contact_name} · {client.contact_email}
                  </div>
                </div>
                <span className="badge badge-success">{client.status}</span>
              </li>
            ))}
          </ul>

          {canManage && (
            <form onSubmit={handleCreateClient} className="form-row" style={{ marginTop: "1rem" }}>
              <input
                className="input"
                placeholder="Client name"
                value={clientName}
                onChange={(e) => setClientName(e.target.value)}
                required
              />
              <input
                className="input"
                placeholder="Contact name"
                value={contactName}
                onChange={(e) => setContactName(e.target.value)}
                required
              />
              <input
                className="input"
                type="email"
                placeholder="Contact email"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-primary btn-sm">Add Client</button>
            </form>
          )}
        </section>

        <section className="card">
          <h2>Client Systems ({systems.length})</h2>
          <ul className="list-clean" style={{ marginTop: "0.75rem" }}>
            {systems.map((sys) => (
              <li key={sys.id} className="list-item">
                <div>
                  <strong>{sys.name}</strong>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-subtle)" }}>
                    {clientNameById.get(sys.client_id) ?? `Client #${sys.client_id}`} · {sys.type}
                  </div>
                </div>
                <span className="badge badge-info">{sys.status}</span>
              </li>
            ))}
          </ul>

          {canManage && clients.length > 0 && (
            <form onSubmit={handleCreateSystem} className="form-row" style={{ marginTop: "1rem" }}>
              <select
                className="select"
                value={systemClientId}
                onChange={(e) => setSystemClientId(Number(e.target.value))}
              >
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              <input
                className="input"
                placeholder="System name"
                value={systemName}
                onChange={(e) => setSystemName(e.target.value)}
                required
              />
              <input
                className="input"
                placeholder="System type"
                value={systemType}
                onChange={(e) => setSystemType(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-primary btn-sm">Add System</button>
            </form>
          )}
        </section>
      </div>
    </Layout>
  );
}
