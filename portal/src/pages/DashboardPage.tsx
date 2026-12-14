import { Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function DashboardPage() {
  const { token, logout } = useAuth();

  if (!token) {
    return <Navigate to="/login" replace />;
  }

  return (
    <main style={{ maxWidth: 720, margin: "4rem auto", fontFamily: "sans-serif" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>Dashboard</h1>
        <button type="button" onClick={logout}>
          Log out
        </button>
      </header>
    </main>
  );
}
