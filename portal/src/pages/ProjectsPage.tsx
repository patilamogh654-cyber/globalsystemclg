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

const NEXT_STAGE: Record<string, string | null> = {
  requirements: "planning",
  planning: "development",
  development: "testing",
  testing: "released",
  released: null,
};

export function ProjectsPage() {
  const { user } = useAuth();
  const canManage = user?.role === "Admin" || user?.role === "PM";
  const canCreateRequirement =
    user?.role === "Admin" || user?.role === "PM" || user?.role === "Developer";

  const [projects, setProjects] = useState<Project[]>([]);
  const [requirements, setRequirements] = useState<Requirement[]>([]);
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

  return (
    <Layout>
      <h1>Projects & Requirements</h1>
      {error && <p role="alert" style={{ color: "#b91c1c" }}>{error}</p>}

      <section style={{ marginTop: "1.5rem" }}>
        <h2>Projects</h2>
        <ul style={{ display: "grid", gap: "0.5rem", paddingLeft: "1.25rem" }}>
          {projects.map((project) => {
            const nextStage = NEXT_STAGE[project.stage];
            return (
              <li key={project.id} style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
                <strong>{project.name}</strong>
                <span
                  style={{
                    padding: "0.15rem 0.5rem",
                    borderRadius: 999,
                    background: "#e0f2fe",
                    fontSize: "0.8rem",
                  }}
                >
                  {project.stage}
                </span>
                {canManage && nextStage && (
                  <button
                    type="button"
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

      <section style={{ marginTop: "2rem" }}>
        <h2>Requirements</h2>
        <ul style={{ display: "grid", gap: "0.5rem", paddingLeft: "1.25rem" }}>
          {requirements.map((req) => (
            <li key={req.id} style={{ display: "flex", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" }}>
              <strong>{req.title}</strong>
              <span
                style={{
                  padding: "0.15rem 0.5rem",
                  borderRadius: 999,
                  background: "#f3f4f6",
                  fontSize: "0.8rem",
                }}
              >
                {req.status}
              </span>
              {canManage && (
                <>
                  <button
                    type="button"
                    onClick={() => void handleRequirementStatus(req.id, "approved")}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleRequirementStatus(req.id, "rejected")}
                  >
                    Reject
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>

        {canCreateRequirement && projects.length > 0 && (
          <form onSubmit={handleCreateRequirement} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginTop: "0.75rem" }}>
            <select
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
              placeholder="Requirement title"
              value={reqTitle}
              onChange={(e) => setReqTitle(e.target.value)}
              required
            />
            <input
              placeholder="Description"
              value={reqDescription}
              onChange={(e) => setReqDescription(e.target.value)}
            />
            <button type="submit">Add Requirement</button>
          </form>
        )}
      </section>
    </Layout>
  );
}
