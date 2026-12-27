import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { chatCopy, normalizeLanguage, speechLang, statusLabel, type ChatLanguage } from "../language";

type Cart = {
  items: { dish_id: string; name: string; quantity: number; line_total: number }[];
  total: number;
  eta_minutes: number | null;
  restaurant: { name: string } | null;
};
type Trace = { name: string; args?: unknown; result?: unknown };
type Message = { role: "user" | "assistant"; content: string; traces?: Trace[] };

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [orderStatus, setOrderStatus] = useState("");
  const [loadError, setLoadError] = useState("");
  const [trackedOrderId, setTrackedOrderId] = useState("");
  const [language, setLanguage] = useState<ChatLanguage>("en");
  const lastTrackedStatus = useRef<Record<string, string>>({});
  const trackingSources = useRef<Record<string, EventSource>>({});
  const languageRef = useRef<ChatLanguage>("en");
  const messagesPane = useRef<HTMLDivElement>(null);
  const copy = chatCopy(language);

  useEffect(() => {
    api("/api/chat")
      .then(async (res) => {
        if (res.status === 401) {
          window.location.href = "/login";
          return null;
        }
        const text = await res.text();
        if (!text) throw new Error("Chat API returned an empty response.");
        const data = JSON.parse(text);
        if (!res.ok) throw new Error(data.error || "Could not load chat.");
        return data;
      })
      .then((data) => {
        if (!data) return;
        setLoadError("");
        const nextLanguage = normalizeLanguage(data.language);
        languageRef.current = nextLanguage;
        setLanguage(nextLanguage);
        setCart(data.cart);
        const activeOrders = data.active_orders?.length ? data.active_orders : data.active_order ? [data.active_order] : [];
        for (const order of activeOrders) {
          if (order?.order_id) watchOrder(order.order_id);
        }
        setMessages(
          (data.messages || [])
            .filter((row: { role: string }) => row.role === "user" || row.role === "assistant")
            .map((row: { role: "user" | "assistant"; content: string; toolTrace?: Trace[] }) => ({
              role: row.role,
              content: row.content,
              traces: row.toolTrace || [],
            })),
        );
      })
      .catch((error) => setLoadError(error instanceof Error ? error.message : "Could not load chat."));
    return () => {
      Object.values(trackingSources.current).forEach((source) => source.close());
      window.speechSynthesis?.cancel();
    };
  }, []);

  useEffect(() => {
    const pane = messagesPane.current;
    if (!pane) return;
    pane.scrollTop = pane.scrollHeight;
  }, [messages, cart]);

  async function send(text: string) {
    if (!text.trim() || busy) return;
    setBusy(true);
    setMessages((current) => [...current, { role: "user", content: text }]);
    setInput("");
    try {
      const response = await api("/api/chat", { method: "POST", body: JSON.stringify({ message: text, stream: true }) });
      if (!response.body || response.headers.get("content-type")?.includes("application/json")) {
        const data = await response.json();
        const reply = data.reply || data.error || chatCopy(languageRef.current).chatRetry;
        setMessages((current) => [...current, { role: "assistant", content: reply, traces: data.traces }]);
        if (data.cart) setCart(data.cart);
        if (data.order?.order_id) watchOrder(data.order.order_id);
        speak(reply);
        return;
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let assistant = "";
      const traces: Trace[] = [];
      setMessages((current) => [...current, { role: "assistant", content: "", traces: [] }]);
      let buffer = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() || "";
        for (const chunk of chunks) {
          const line = chunk.replace(/^data: /, "");
          if (!line) continue;
          let event: { type?: string; delta?: string; name?: string; args?: unknown; result?: unknown; cart?: Cart; reply?: string; traces?: Trace[]; error?: string; order?: { order_id?: string } };
          try { event = JSON.parse(line); } catch { continue; }
          if (event.type === "text") {
            assistant += event.delta || "";
            setMessages((current) => {
              const next = [...current];
              next[next.length - 1] = { role: "assistant", content: assistant, traces };
              return next;
            });
          }
          if (event.type === "tool-call") traces.push({ name: event.name || "tool", args: event.args });
          if (event.type === "tool-result") {
            const last = traces[traces.length - 1];
            if (last) last.result = event.result;
          }
          if (event.type === "cart" && event.cart) setCart(event.cart);
          if (event.type === "done") {
            assistant = event.reply || assistant;
            if (event.cart) setCart(event.cart);
            const placedTrace = [...(event.traces || traces)].reverse().find((trace) => trace.name === "place_order");
            const placedId = event.order?.order_id || (placedTrace?.result as { order_id?: string } | undefined)?.order_id;
            if (placedId) watchOrder(placedId);
            setMessages((current) => {
              const next = [...current];
              next[next.length - 1] = { role: "assistant", content: assistant, traces: event.traces || traces };
              return next;
            });
          }
          if (event.type === "error") {
            assistant = event.error || chatCopy(languageRef.current).chatFailed;
            setMessages((current) => {
              const next = [...current];
              next[next.length - 1] = { role: "assistant", content: assistant, traces };
              return next;
            });
          }
        }
      }
      speak(assistant);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Could not send that message.";
      setMessages((current) => [...current, { role: "assistant", content: message }]);
    } finally {
      setBusy(false);
    }
  }

  function refreshTrackingLabel() {
    const entries = Object.entries(lastTrackedStatus.current);
    if (!entries.length) {
      setOrderStatus("");
      setTrackedOrderId("");
      return;
    }
    setTrackedOrderId(entries.map(([id]) => id).join(", "));
    setOrderStatus(entries.map(([id, status]) => `${id}: ${statusLabel(languageRef.current, status)}`).join(" · "));
  }

  function watchOrder(orderId: string) {
    trackingSources.current[orderId]?.close();
    const source = new EventSource(`/api/orders/${orderId}/events`, { withCredentials: true });
    trackingSources.current[orderId] = source;
    source.onmessage = (event) => {
      let data: { status?: string; order_id?: string };
      try { data = JSON.parse(event.data); } catch { return; }
      if (!data.status) return;
      const previous = lastTrackedStatus.current[orderId];
      lastTrackedStatus.current[orderId] = data.status;
      refreshTrackingLabel();
      if (previous === data.status) return;
      setMessages((current) => [...current, { role: "assistant", content: chatCopy(languageRef.current).trackingUpdate(String(data.order_id), String(data.status)) }]);
      if (data.status === "DELIVERED" || data.status === "CANCELLED") {
        source.close();
        delete lastTrackedStatus.current[orderId];
        refreshTrackingLabel();
      }
    };
    source.onerror = () => {
      if (trackingSources.current[orderId] !== source) return;
      source.close();
      const status = lastTrackedStatus.current[orderId];
      if (status === "DELIVERED" || status === "CANCELLED") return;
      window.setTimeout(() => {
        if (trackingSources.current[orderId] === source) watchOrder(orderId);
      }, 2000);
    };
  }

  function speak(text: string) {
    if (!text || typeof window === "undefined" || !window.speechSynthesis) return;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = speechLang(languageRef.current);
    utterance.onstart = () => setSpeaking(true);
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    window.speechSynthesis.cancel();
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  }

  function stopSpeaking() {
    window.speechSynthesis?.cancel();
    setSpeaking(false);
  }

  function startVoice() {
    const SpeechRecognitionCtor = (window as unknown as { webkitSpeechRecognition?: new () => SpeechRecognition }).webkitSpeechRecognition
      || (window as unknown as { SpeechRecognition?: new () => SpeechRecognition }).SpeechRecognition;
    if (!SpeechRecognitionCtor) {
      alert("Voice input is not supported in this browser.");
      return;
    }
    const recognition = new SpeechRecognitionCtor();
    recognition.lang = speechLang(languageRef.current);
    recognition.onresult = (event: SpeechRecognitionEvent) => {
      const said = event.results[0][0].transcript;
      setInput(said);
      void send(said);
    };
    recognition.onend = () => setListening(false);
    setListening(true);
    recognition.start();
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    await send(input);
  }

  return (
    <div className="chat-layout">
      <section className="chat-panel">
        <header className="chat-header">
          <div>
            <p className="accent" style={{ fontSize: 12, letterSpacing: "0.2em", textTransform: "uppercase" }}>Twiggy Genie</p>
            <h1 className="display" style={{ fontSize: 32, margin: 0 }}>{copy.heading}</h1>
          </div>
          <div className="chat-header-actions">
            <Link to="/profile" className="btn ghost">Profile</Link>
            <button className="btn ghost" onClick={async () => { await api("/api/auth/logout", { method: "POST" }); window.location.href = "/"; }}>Log out</button>
          </div>
        </header>
        {loadError ? <p className="accent">{loadError}</p> : null}
        <div className="messages" ref={messagesPane}>
          {messages.map((message, index) => (
            <article key={index} className={message.role === "user" ? "bubble-user" : "bubble-assistant"}>
              <p style={{ whiteSpace: "pre-wrap", margin: 0 }}>{message.content}</p>
              {message.traces?.length ? (
                <ol className="muted" style={{ fontSize: 12 }}>
                  {message.traces.map((trace, traceIndex) => (
                    <li key={traceIndex}>tool · {trace.name}{trace.args ? ` ${JSON.stringify(trace.args)}` : ""}</li>
                  ))}
                </ol>
              ) : null}
            </article>
          ))}
        </div>
        {orderStatus ? <p className="tracking-line">{copy.liveTracking}{trackedOrderId ? ` · ${trackedOrderId}` : ""}: {orderStatus}</p> : null}
        <form onSubmit={onSubmit} className="composer">
          <input value={input} onChange={(event) => setInput(event.target.value)} placeholder={copy.placeholder} className="field" />
          <button type="button" onClick={startVoice} className="btn ghost">{listening ? copy.listening : copy.voice}</button>
          <button type="button" onClick={stopSpeaking} className="btn ghost">{copy.stop}</button>
          <button disabled={busy} className="btn">{copy.send}</button>
        </form>
      </section>
      <aside className="card chat-cart">
        <h2 className="display">Live cart</h2>
        <p className="muted">{cart?.restaurant?.name || "No restaurant yet"}</p>
        <ul>
          {cart?.items?.length ? cart.items.map((item) => (
            <li key={item.dish_id} style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
              <span>{item.quantity} × {item.name}</span>
              <span>₹{item.line_total}</span>
            </li>
          )) : <li className="muted">{copy.emptyCart}</li>}
        </ul>
        <div style={{ marginTop: 24, borderTop: "1px solid var(--line)", paddingTop: 16, fontSize: 14 }}>
          <p>Total: ₹{cart?.total ?? 0}</p>
          <p>ETA: {cart?.eta_minutes ? `${cart.eta_minutes} min` : "—"}</p>
          <p className="muted">{copy.previewHint}</p>
        </div>
      </aside>
    </div>
  );
}

type SpeechRecognition = { lang: string; start: () => void; onresult: ((event: SpeechRecognitionEvent) => void) | null; onend: (() => void) | null };
type SpeechRecognitionEvent = { results: { [index: number]: { [index: number]: { transcript: string } } } };
