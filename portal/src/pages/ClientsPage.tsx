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

  return (
    <Layout>
      <h1>Clients & Systems</h1>
      {error && <p role="alert" style={{ color: "#b91c1c" }}>{error}</p>}

      <section style={{ marginTop: "1.5rem" }}>
        <h2>Clients</h2>
        <ul>
          {clients.map((client) => (
            <li key={client.id}>
              <strong>{client.name}</strong> — {client.contact_name} ({client.contact_email}) [
              {client.status}]
            </li>
          ))}
        </ul>

        {canManage && (
          <form onSubmit={handleCreateClient} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginTop: "0.75rem" }}>
            <input
              placeholder="Client name"
              value={clientName}
              onChange={(e) => setClientName(e.target.value)}
              required
            />
            <input
              placeholder="Contact name"
              value={contactName}
              onChange={(e) => setContactName(e.target.value)}
              required
            />
            <input
              type="email"
              placeholder="Contact email"
              value={contactEmail}
              onChange={(e) => setContactEmail(e.target.value)}
              required
            />
            <button type="submit">Add Client</button>
          </form>
        )}
      </section>

      <section style={{ marginTop: "2rem" }}>
        <h2>Client Systems</h2>
        <ul>
          {systems.map((sys) => (
            <li key={sys.id}>
              <strong>{sys.name}</strong> ({sys.type}) — Client #{sys.client_id} [{sys.status}]
            </li>
          ))}
        </ul>

        {canManage && clients.length > 0 && (
          <form onSubmit={handleCreateSystem} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginTop: "0.75rem" }}>
            <select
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
              placeholder="System name"
              value={systemName}
              onChange={(e) => setSystemName(e.target.value)}
              required
            />
            <input
              placeholder="System type"
              value={systemType}
              onChange={(e) => setSystemType(e.target.value)}
              required
            />
            <button type="submit">Add System</button>
          </form>
        )}
      </section>
    </Layout>
  );
}
