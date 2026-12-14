import { useEffect, useState, type FormEvent } from "react";
import { apiFetch } from "../api/client";
import { Layout } from "../components/Layout";
import { useAuth } from "../context/AuthContext";

interface Project {
  id: number;
  client_system_id: number;
  name: string;
  stage: string;
}

interface Requirement {
  id: number;
  project_id: number;
  title: string;
  description: string;
  status: "draft" | "approved" | "rejected";
  created_by: number;
}

const STAGES = ["requirements", "planning", "development", "testing", "released"] as const;

const NEXT_STAGE: Record<string, string | null> = {
  requirements: "planning",
  planning: "development",
  development: "testing",
  testing: "released",
  released: null,
};

function statusBadgeClass(status: Requirement["status"]): string {
  if (status === "approved") return "badge badge-success";
  if (status === "rejected") return "badge badge-danger";
  return "badge badge-warning";
}

export function ProjectsPage() {
  const { user } = useAuth();
  const canManage = user?.role === "Admin" || user?.role === "PM";
  const canCreateRequirement =
    user?.role === "Admin" || user?.role === "PM" || user?.role === "Developer";

  const [projects, setProjects] = useState<Project[]>([]);
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [statusFilter, setStatusFilter] = useState<"all" | Requirement["status"]>("all");
  const [error, setError] = useState<string | null>(null);

  const [reqProjectId, setReqProjectId] = useState<number>(0);
  const [reqTitle, setReqTitle] = useState("");
  const [reqDescription, setReqDescription] = useState("");

  async function loadData() {
    try {
      const [projectsData, reqsData] = await Promise.all([
        apiFetch<Project[]>("/projects"),
        apiFetch<Requirement[]>("/requirements"),
      ]);
      setProjects(projectsData);
      setRequirements(reqsData);
      if (projectsData.length > 0 && reqProjectId === 0) {
        setReqProjectId(projectsData[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load projects");
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function handleAdvanceStage(projectId: number, nextStage: string) {
    setError(null);
    try {
      await apiFetch<Project>(`/projects/${projectId}/stage`, {
        method: "PATCH",
        body: JSON.stringify({ stage: nextStage }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to advance stage");
    }
  }

  async function handleRequirementStatus(reqId: number, status: "approved" | "rejected") {
    setError(null);
    try {
      await apiFetch<Requirement>(`/requirements/${reqId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    }
  }

  async function handleCreateRequirement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    try {
      await apiFetch<Requirement>("/requirements", {
        method: "POST",
        body: JSON.stringify({
          project_id: reqProjectId,
          title: reqTitle,
          description: reqDescription,
        }),
      });
      setReqTitle("");
      setReqDescription("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create requirement");
    }
  }

  const filteredRequirements =
    statusFilter === "all"
      ? requirements
      : requirements.filter((r) => r.status === statusFilter);

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Projects & Requirements</h1>
          <p className="page-subtitle">
            Track delivery stages and review project requirements
          </p>
        </div>
      </div>

      {error && <p role="alert" className="alert-error">{error}</p>}

      <section className="card">
        <h2>Projects ({projects.length})</h2>
        <ul className="list-clean" style={{ marginTop: "0.75rem" }}>
          {projects.map((project) => {
            const nextStage = NEXT_STAGE[project.stage];
            const currentIdx = STAGES.indexOf(project.stage as (typeof STAGES)[number]);
            return (
              <li key={project.id} className="list-item">
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <strong>{project.name}</strong>
                    <span className="badge badge-info">{project.stage}</span>
                  </div>
                  <div className="pipeline">
                    {STAGES.map((stage, idx) => (
                      <span
                        key={stage}
                        className={`pipeline-step${
                          idx < currentIdx ? " done" : idx === currentIdx ? " current" : ""
                        }`}
                      >
                        {stage}
                      </span>
                    ))}
                  </div>
                </div>
                {canManage && nextStage && (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => void handleAdvanceStage(project.id, nextStage)}
                  >
                    Move to {nextStage}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      <section className="card" style={{ marginTop: "1.25rem" }}>
        <div className="page-header" style={{ marginBottom: "0.9rem" }}>
          <h2>Requirements ({filteredRequirements.length})</h2>
          <div className="form-row">
            {(["all", "draft", "approved", "rejected"] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                className={`btn btn-sm${statusFilter === tab ? " btn-primary" : ""}`}
                onClick={() => setStatusFilter(tab)}
              >
                {tab}
              </button>
            ))}
          </div>
        </div>

        <ul className="list-clean">
          {filteredRequirements.map((req) => (
            <li key={req.id} className="list-item">
              <div style={{ maxWidth: "70%" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                  <strong>{req.title}</strong>
                  <span className={statusBadgeClass(req.status)}>{req.status}</span>
                </div>
                {req.description && (
                  <div style={{ fontSize: "0.82rem", color: "var(--text-subtle)", marginTop: "0.2rem" }}>
                    {req.description}
                  </div>
                )}
              </div>
              {canManage && (
                <div className="form-row">
                  <button
                    type="button"
                    className="btn btn-success btn-sm"
                    onClick={() => void handleRequirementStatus(req.id, "approved")}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => void handleRequirementStatus(req.id, "rejected")}
                  >
                    Reject
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>

        {canCreateRequirement && projects.length > 0 && (
          <form onSubmit={handleCreateRequirement} className="form-row" style={{ marginTop: "1rem" }}>
            <select
              className="select"
              value={reqProjectId}
              onChange={(e) => setReqProjectId(Number(e.target.value))}
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <input
              className="input"
              placeholder="Requirement title"
              value={reqTitle}
              onChange={(e) => setReqTitle(e.target.value)}
              required
            />
            <input
              className="input"
              style={{ flex: 1, minWidth: 200 }}
              placeholder="Description"
              value={reqDescription}
              onChange={(e) => setReqDescription(e.target.value)}
            />
            <button type="submit" className="btn btn-primary btn-sm">Add Requirement</button>
          </form>
        )}
      </section>
    </Layout>
  );
}
