import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

const cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

type User = {
  name: string;
  diet: string;
  city: string;
  address: string;
  budget: number;
  allergens: string[];
  language: string;
};

export default function ProfilePage() {
  const [user, setUser] = useState<User | null>(null);
  const [saved, setSaved] = useState("");

  useEffect(() => {
    api("/api/profile")
      .then(async (res) => {
        if (res.status === 401) {
          window.location.href = "/login";
          return null;
        }
        return res.json();
      })
      .then((data) => {
        if (data?.user) setUser({ ...data.user, language: data.user.language || "en" });
      });
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user) return;
    const response = await api("/api/profile", { method: "PATCH", body: JSON.stringify(user) });
    const data = await response.json();
    if (!response.ok) {
      setSaved(data.error || "Could not save profile");
      return;
    }
    setUser(data.user);
    setSaved("Profile saved");
  }

  if (!user) return <main className="page">Loading profile…</main>;

  return (
    <main className="page" style={{ maxWidth: 480 }}>
      <Link to="/chat" className="accent">Back to Genie</Link>
      <h1 className="display" style={{ fontSize: 40 }}>Your profile</h1>
      <form onSubmit={onSubmit} className="card stack">
        <input value={user.name} onChange={(e) => setUser((current) => current ? { ...current, name: e.target.value } : current)} className="field" />
        <select value={user.diet} onChange={(e) => setUser((current) => current ? { ...current, diet: e.target.value } : current)} className="field">
          <option value="veg">Vegetarian</option>
          <option value="jain">Jain</option>
          <option value="eggetarian">Eggetarian</option>
          <option value="nonveg">Non-veg</option>
        </select>
        <label className="stack" style={{ fontSize: 14 }}>
          Chat language
          <select value={user.language || "en"} onChange={(e) => setUser((current) => current ? { ...current, language: e.target.value } : current)} className="field">
            <option value="en">English</option>
            <option value="hi">Hindi</option>
            <option value="hinglish">Hinglish</option>
          </select>
        </label>
        <select
          value={user.city}
          onChange={(e) => {
            const city = e.target.value;
            const defaults: Record<string, string> = {
              Bengaluru: "MG Road, Bengaluru",
              Mumbai: "Fort, Mumbai",
              Delhi: "Connaught Place, Delhi",
              Hyderabad: "Banjara Hills, Hyderabad",
              Chennai: "T Nagar, Chennai",
              Pune: "FC Road, Pune",
            };
            setUser((current) => current ? { ...current, city, address: current.address === defaults[current.city] ? defaults[city] : current.address } : current);
          }}
          className="field"
        >
          {cities.map((city) => <option key={city}>{city}</option>)}
        </select>
        <input value={user.address} onChange={(e) => setUser((current) => current ? { ...current, address: e.target.value } : current)} className="field" />
        <input value={user.allergens.join(", ")} onChange={(e) => setUser((current) => current ? { ...current, allergens: e.target.value.split(",").map((item) => item.trim()).filter(Boolean) } : current)} className="field" />
        <label className="stack" style={{ fontSize: 14 }}>
          Budget (₹)
          <span className="muted">Default maximum amount Genie should stay under for an order.</span>
          <input type="number" min={1} value={user.budget} onChange={(e) => setUser((current) => current ? { ...current, budget: Number(e.target.value) } : current)} className="field" />
        </label>
        <button className="btn">Save</button>
        {saved ? <p style={{ color: "var(--leaf)" }}>{saved}</p> : null}
      </form>
    </main>
  );
}
