import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function LoginPage() {
  const { token, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (token) {
    return <Navigate to="/dashboard" replace />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to sign in. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-backdrop">
      <main className="auth-card">
        <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", marginBottom: "1rem" }}>
          <span className="brand-mark">GS</span>
          <span style={{ fontWeight: 700, fontSize: "1.05rem" }}>Global System</span>
        </div>
        <h1 style={{ fontSize: "1.4rem" }}>Sign in</h1>
        <p className="page-subtitle" style={{ marginBottom: "1.25rem" }}>
          Internal operations & billing portal
        </p>

        <form onSubmit={handleSubmit} style={{ display: "grid", gap: "0.9rem" }}>
          <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.875rem", fontWeight: 500 }}>
            Email
            <input
              className="input"
              type="email"
              name="email"
              placeholder="name@globalsystem.local"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.875rem", fontWeight: 500 }}>
            Password
            <input
              className="input"
              type="password"
              name="password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          {error && (
            <p role="alert" className="alert-error" style={{ margin: 0 }}>
              {error}
            </p>
          )}
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </main>
    </div>
  );
}
