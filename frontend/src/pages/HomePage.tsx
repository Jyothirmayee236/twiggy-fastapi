import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";

export default function HomePage() {
  const navigate = useNavigate();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    api("/api/auth/me")
      .then((res) => {
        if (res.ok) navigate("/chat");
        else setReady(true);
      })
      .catch(() => setReady(true));
  }, [navigate]);

  if (!ready) return <main className="page">Loading…</main>;

  return (
    <main className="page center">
      <p className="accent" style={{ letterSpacing: "0.25em", textTransform: "uppercase", fontSize: 14 }}>Twiggy · 6 cities</p>
      <h1 className="display" style={{ fontSize: "clamp(2.5rem, 6vw, 4.5rem)", lineHeight: 1.1, maxWidth: 720 }}>
        Order dinner from any AI assistant.
      </h1>
      <p className="muted" style={{ maxWidth: 640, fontSize: 18 }}>
        Genie uses the same MCP tools as Claude, Cursor, or ChatGPT. Diet, allergens, budget, and a
        confirmation id are enforced in code before any order is placed.
      </p>
      <div className="row" style={{ marginTop: 32 }}>
        <Link className="btn" to="/signup">Create account</Link>
        <Link className="btn ghost" to="/login">Log in</Link>
      </div>
    </main>
  );
}
