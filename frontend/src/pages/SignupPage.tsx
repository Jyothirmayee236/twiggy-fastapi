import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";

const cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function SignupPage() {
  const navigate = useNavigate();
  const [error, setError] = useState("");

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const allergens = String(form.get("allergens") || "").split(",").map((item) => item.trim()).filter(Boolean);
    const response = await api("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify({
        name: form.get("name"),
        email: form.get("email"),
        password: form.get("password"),
        diet: form.get("diet"),
        city: form.get("city"),
        address: form.get("address"),
        budget: Number(form.get("budget") || 500),
        allergens,
      }),
    });
    const data = await response.json();
    if (!response.ok) {
      setError(data.error || "Signup failed");
      return;
    }
    navigate("/chat");
  }

  return (
    <main className="page center" style={{ maxWidth: 480 }}>
      <h1 className="display" style={{ fontSize: 40 }}>Create your Twiggy profile</h1>
      <form onSubmit={onSubmit} className="card stack" style={{ marginTop: 32 }}>
        <input name="name" required placeholder="Name" className="field" />
        <input name="email" type="email" required placeholder="Email" className="field" />
        <input name="password" type="password" required placeholder="Password" className="field" />
        <select name="diet" className="field" defaultValue="veg">
          <option value="veg">Vegetarian</option>
          <option value="jain">Jain</option>
          <option value="eggetarian">Eggetarian</option>
          <option value="nonveg">Non-veg</option>
        </select>
        <select name="city" className="field" defaultValue="Bengaluru">
          {cities.map((city) => <option key={city}>{city}</option>)}
        </select>
        <input name="address" placeholder="Delivery address" className="field" />
        <input name="allergens" placeholder="Allergens, comma separated (peanut, dairy)" className="field" />
        <input name="budget" type="number" defaultValue={500} className="field" />
        {error ? <p className="accent">{error}</p> : null}
        <button className="btn">Sign up</button>
      </form>
      <p className="muted">Already have an account? <Link to="/login">Log in</Link></p>
    </main>
  );
}
