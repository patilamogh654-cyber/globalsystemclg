import { useEffect, useState, type FormEvent } from "react";
import { apiFetch } from "../api/client";
import { Layout } from "../components/Layout";
import { useAuth } from "../context/AuthContext";

interface Project {
  id: number;
  name: string;
  stage: string;
}

interface BillingAskResponse {
  answer: string;
  loops: number;
  tools_called: string[];
}

interface ChatMessage {
  sender: "user" | "assistant";
  text: string;
}

interface AgentApproval {
  id: number;
  agent_name: string;
  proposed_data: {
    project_id: number;
    title: string;
    description: string;
    duplicate_flag?: boolean;
    similar_titles?: string[];
  };
  status: "pending" | "approved" | "rejected";
  decided_by: number | null;
  created_requirement_id?: number | null;
}

export function AIHelpPage() {
  const { user } = useAuth();
  const canPropose =
    user?.role === "Admin" || user?.role === "PM" || user?.role === "Developer";
  const canDecide = user?.role === "Admin" || user?.role === "PM";

  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [asking, setAsking] = useState(false);

  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState<number>(0);
  const [prompt, setPrompt] = useState("");
  const [proposing, setProposing] = useState(false);

  const [approvals, setApprovals] = useState<AgentApproval[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function loadData() {
    try {
      const [projectsData, approvalsData] = await Promise.all([
        apiFetch<Project[]>("/projects"),
        apiFetch<AgentApproval[]>("/agents/requirements/approvals"),
      ]);
      setProjects(projectsData);
      setApprovals(approvalsData);
      if (projectsData.length > 0 && projectId === 0) {
        setProjectId(projectsData[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load AI Help data");
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function handleAsk(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question.trim()) return;
    const q = question.trim();
    setError(null);
    setAsking(true);
    setMessages((prev) => [...prev, { sender: "user", text: q }]);
    setQuestion("");
    try {
      const res = await apiFetch<BillingAskResponse>("/agents/billing-analyst/ask", {
        method: "POST",
        body: JSON.stringify({ question: q }),
      });
      setMessages((prev) => [...prev, { sender: "assistant", text: res.answer }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Billing Analyst request failed");
    } finally {
      setAsking(false);
    }
  }

  async function handlePropose(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!prompt.trim() || projectId === 0) return;
    setError(null);
    setProposing(true);
    try {
      await apiFetch<AgentApproval>("/agents/requirements/propose", {
        method: "POST",
        body: JSON.stringify({ project_id: projectId, prompt: prompt.trim() }),
      });
      setPrompt("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Requirement proposal failed");
    } finally {
      setProposing(false);
    }
  }

  async function handleDecide(approvalId: number, decision: "approved" | "rejected") {
    setError(null);
    try {
      await apiFetch<AgentApproval>(
        `/agents/requirements/approvals/${approvalId}/decide`,
        {
          method: "POST",
          body: JSON.stringify({ decision }),
        },
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval decision failed");
    }
  }

  return (
    <Layout>
      <h1>AI Help</h1>
      {error && (
        <p role="alert" style={{ color: "#b91c1c" }}>
          {error}
        </p>
      )}

      <section style={{ marginTop: "1.5rem" }}>
        <h2>Billing Analyst</h2>
        <div
          data-testid="billing-chat-log"
          style={{
            border: "1px solid #e5e7eb",
            borderRadius: 8,
            padding: "0.75rem",
            minHeight: 100,
            marginBottom: "0.75rem",
            display: "grid",
            gap: "0.5rem",
            background: "#f9fafb",
          }}
        >
          {messages.length === 0 && (
            <span style={{ color: "#6b7280", fontSize: "0.875rem" }}>
              Ask a question about client usage or invoices.
            </span>
          )}
          {messages.map((msg, idx) => (
            <div key={idx}>
              <strong>{msg.sender === "user" ? "You" : "Billing Analyst"}:</strong>{" "}
              {msg.text}
            </div>
          ))}
        </div>

        <form onSubmit={handleAsk} style={{ display: "flex", gap: "0.5rem" }}>
          <input
            aria-label="Billing question"
            placeholder="Ask Billing Analyst..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            style={{ flex: 1, padding: "0.5rem" }}
          />
          <button type="submit" disabled={asking}>
            {asking ? "Asking..." : "Ask Analyst"}
          </button>
        </form>
      </section>

      <section style={{ marginTop: "2rem" }}>
        <h2>Requirements Agent Proposals</h2>
        {canPropose && projects.length > 0 && (
          <form
            onSubmit={handlePropose}
            style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "1rem" }}
          >
            <select
              aria-label="Proposal project"
              value={projectId}
              onChange={(e) => setProjectId(Number(e.target.value))}
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <input
              aria-label="Requirement prompt"
              placeholder="Describe requirement in plain English..."
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              style={{ flex: 1, minWidth: 240, padding: "0.5rem" }}
              required
            />
            <button type="submit" disabled={proposing}>
              {proposing ? "Proposing..." : "Propose Requirement"}
            </button>
          </form>
        )}

        <ul style={{ display: "grid", gap: "0.75rem", paddingLeft: "1.25rem" }}>
          {approvals.map((appItem) => (
            <li key={appItem.id} data-testid={`approval-${appItem.id}`}>
              <div>
                <strong>{appItem.proposed_data.title}</strong> [{appItem.status}]
                {appItem.proposed_data.duplicate_flag && (
                  <span style={{ color: "#b45309", marginLeft: "0.5rem" }}>
                    (Potential duplicate)
                  </span>
                )}
              </div>
              <div style={{ fontSize: "0.875rem", color: "#4b5563" }}>
                {appItem.proposed_data.description}
              </div>
              {canDecide && appItem.status === "pending" && (
                <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.35rem" }}>
                  <button
                    type="button"
                    onClick={() => void handleDecide(appItem.id, "approved")}
                  >
                    Approve Proposal
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDecide(appItem.id, "rejected")}
                  >
                    Reject Proposal
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>
    </Layout>
  );
}
