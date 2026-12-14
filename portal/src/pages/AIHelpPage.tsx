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

const SAMPLE_QUESTIONS = [
  "Why did Prudent's invoice go up?",
  "Compare September and October usage for Prudent Clothing.",
];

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
      <div className="page-header">
        <div>
          <h1>AI Help</h1>
          <p className="page-subtitle">
            Read-only Billing Analyst & human-approved Requirements Agent
          </p>
        </div>
      </div>

      {error && <p role="alert" className="alert-error">{error}</p>}

      <div className="grid-2">
        <section className="card">
          <h2>Billing Analyst</h2>
          <p style={{ fontSize: "0.82rem", color: "var(--text-subtle)" }}>
            Read-only assistant backed by metered usage and invoice tools.
          </p>

          <div className="form-row" style={{ marginBottom: "0.75rem" }}>
            {SAMPLE_QUESTIONS.map((sample) => (
              <button
                key={sample}
                type="button"
                className="btn btn-sm"
                onClick={() => setQuestion(sample)}
              >
                {sample}
              </button>
            ))}
          </div>

          <div className="chat-box" data-testid="billing-chat-log">
            {messages.length === 0 && (
              <span style={{ color: "var(--text-subtle)", fontSize: "0.875rem" }}>
                Ask a question about client usage or invoices.
              </span>
            )}
            {messages.map((msg, idx) => (
              <div
                key={idx}
                className={`chat-bubble${msg.sender === "user" ? " user" : ""}`}
              >
                <strong>{msg.sender === "user" ? "You" : "Billing Analyst"}:</strong>{" "}
                {msg.text}
              </div>
            ))}
          </div>

          <form onSubmit={handleAsk} className="form-row">
            <input
              className="input"
              aria-label="Billing question"
              placeholder="Ask Billing Analyst..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              style={{ flex: 1 }}
            />
            <button type="submit" className="btn btn-primary" disabled={asking}>
              {asking ? "Asking..." : "Ask Analyst"}
            </button>
          </form>
        </section>

        <section className="card">
          <h2>Requirements Agent Proposals</h2>
          <p style={{ fontSize: "0.82rem", color: "var(--text-subtle)" }}>
            Proposals pause for PM/Admin approval before writing to the project.
          </p>

          {canPropose && projects.length > 0 && (
            <form onSubmit={handlePropose} className="form-row" style={{ marginBottom: "1rem" }}>
              <select
                className="select"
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
                className="input"
                aria-label="Requirement prompt"
                placeholder="Describe requirement in plain English..."
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                style={{ flex: 1, minWidth: 200 }}
                required
              />
              <button type="submit" className="btn btn-primary" disabled={proposing}>
                {proposing ? "Proposing..." : "Propose Requirement"}
              </button>
            </form>
          )}

          <ul className="list-clean">
            {approvals.map((appItem) => (
              <li
                key={appItem.id}
                className="list-item"
                data-testid={`approval-${appItem.id}`}
                style={{ alignItems: "flex-start" }}
              >
                <div style={{ flex: 1 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", flexWrap: "wrap" }}>
                    <strong>{appItem.proposed_data.title}</strong>
                    <span
                      className={`badge${
                        appItem.status === "approved"
                          ? " badge-success"
                          : appItem.status === "rejected"
                            ? " badge-danger"
                            : " badge-warning"
                      }`}
                    >
                      [{appItem.status}]
                    </span>
                    {appItem.proposed_data.duplicate_flag && (
                      <span className="badge badge-warning">Potential duplicate</span>
                    )}
                  </div>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-subtle)", marginTop: "0.25rem" }}>
                    {appItem.proposed_data.description}
                  </div>
                </div>
                {canDecide && appItem.status === "pending" && (
                  <div className="form-row">
                    <button
                      type="button"
                      className="btn btn-success btn-sm"
                      onClick={() => void handleDecide(appItem.id, "approved")}
                    >
                      Approve Proposal
                    </button>
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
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
      </div>
    </Layout>
  );
}
