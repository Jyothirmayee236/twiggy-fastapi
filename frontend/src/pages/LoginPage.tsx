import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";

export default function LoginPage() {
  const navigate = useNavigate();
  const [error, setError] = useState("");

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const response = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
    });
    const data = await response.json();
    if (!response.ok) {
      setError(data.error || "Login failed");
      return;
    }
    navigate("/chat");
  }

  return (
    <main className="page center" style={{ maxWidth: 420 }}>
      <h1 className="display" style={{ fontSize: 40 }}>Welcome back</h1>
      <form onSubmit={onSubmit} className="card stack" style={{ marginTop: 32 }}>
        <input name="email" type="email" required placeholder="Email" className="field" />
        <input name="password" type="password" required placeholder="Password" className="field" />
        {error ? <p className="accent">{error}</p> : null}
        <button className="btn">Log in</button>
      </form>
      <p className="muted">New here? <Link to="/signup">Create an account</Link></p>
    </main>
  );
}
