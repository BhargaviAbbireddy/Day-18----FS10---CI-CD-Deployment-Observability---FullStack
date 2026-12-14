import { useEffect, useState } from "react";

export default function App() {
  const [health, setHealth] = useState(null);
  const [tickets, setTickets] = useState([]);
  const [summary, setSummary] = useState(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function refreshAll() {
    try {
      const [hRes, tRes, oRes] = await Promise.all([
        fetch("/health"),
        fetch("/api/tickets"),
        fetch("/observability/summary"),
      ]);
      setHealth(await hRes.json());
      setTickets(await tRes.json());
      setSummary(await oRes.json());
      setError("");
    } catch (err) {
      setError(`Backend unavailable: ${err.message}`);
    }
  }

  useEffect(() => {
    refreshAll();
  }, []);

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await fetch("/api/tickets/triage", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, description }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setTitle("");
      setDescription("");
      await refreshAll();
    } catch (err) {
      setError(`Failed to create ticket: ${err.message}`);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main style={{ maxWidth: 1080, margin: "24px auto", padding: "0 16px", fontFamily: "system-ui, sans-serif" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "2px solid #1b4f72", paddingBottom: 12 }}>
        <div>
          <h1 style={{ margin: 0, color: "#1b4f72" }}>FS10 Support Ticket &amp; AI Triage Console</h1>
          <p style={{ margin: "4px 0 0", color: "#475569" }}>Day 18 • CI/CD, Docker Compose &amp; OpenTelemetry Observability</p>
        </div>
        <div>
          <strong>Health:</strong>{" "}
          <span>{health ? `${health.status.toUpperCase()} (DB: ${health.checks?.database})` : "Checking..."}</span>
        </div>
      </header>

      {error && <p style={{ background: "#fee2e2", color: "#991b1b", padding: 10, borderRadius: 6 }}>{error}</p>}

      {summary && (
        <section style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12, marginTop: 16 }}>
          <div style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: 12 }}>
            <div style={{ fontSize: 12, color: "#64748b" }}>TOTAL REQUESTS</div>
            <div style={{ fontSize: 22, fontWeight: 700 }}>{summary.total_requests}</div>
          </div>
          <div style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: 12 }}>
            <div style={{ fontSize: 12, color: "#64748b" }}>ERROR RATE</div>
            <div style={{ fontSize: 22, fontWeight: 700 }}>{summary.error_rate_pct}%</div>
          </div>
          <div style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: 12 }}>
            <div style={{ fontSize: 12, color: "#64748b" }}>P95 LATENCY</div>
            <div style={{ fontSize: 22, fontWeight: 700 }}>{summary.p95_latency_ms} ms</div>
          </div>
          <div style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: 12 }}>
            <div style={{ fontSize: 12, color: "#64748b" }}>LLM COST (USD)</div>
            <div style={{ fontSize: 22, fontWeight: 700 }}>${summary.total_llm_cost_usd.toFixed(5)}</div>
          </div>
        </section>
      )}

      <section style={{ marginTop: 20, border: "1px solid #cbd5e1", borderRadius: 8, padding: 16 }}>
        <h2 style={{ marginTop: 0, fontSize: 16, color: "#1b4f72" }}>Submit &amp; AI-Triage Ticket</h2>
        <form onSubmit={handleSubmit} style={{ display: "grid", gap: 10 }}>
          <input
            aria-label="Ticket title"
            required
            minLength={3}
            placeholder="Ticket title (e.g., VPN drops every 10 minutes)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            style={{ padding: 8, borderRadius: 4, border: "1px solid #94a3b8" }}
          />
          <textarea
            aria-label="Ticket description"
            required
            minLength={5}
            rows={3}
            placeholder="Describe the issue..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            style={{ padding: 8, borderRadius: 4, border: "1px solid #94a3b8" }}
          />
          <button
            type="submit"
            disabled={submitting}
            style={{ width: 180, padding: "8px 14px", background: "#1b4f72", color: "#fff", border: "none", borderRadius: 6, cursor: "pointer" }}
          >
            {submitting ? "Triaging..." : "Submit & AI Triage"}
          </button>
        </form>
      </section>

      <section style={{ marginTop: 20 }}>
        <h2 style={{ fontSize: 16, color: "#1b4f72" }}>Recent Tickets ({tickets.length})</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
          <thead>
            <tr style={{ background: "#f1f5f9", textAlign: "left" }}>
              <th style={{ padding: 8 }}>ID</th>
              <th style={{ padding: 8 }}>Title</th>
              <th style={{ padding: 8 }}>Category</th>
              <th style={{ padding: 8 }}>Priority</th>
              <th style={{ padding: 8 }}>SLA</th>
              <th style={{ padding: 8 }}>Status</th>
            </tr>
          </thead>
          <tbody>
            {tickets.map((t) => (
              <tr key={t.id} style={{ borderBottom: "1px solid #e2e8f0" }}>
                <td style={{ padding: 8 }}>#{t.id}</td>
                <td style={{ padding: 8 }}>{t.title}</td>
                <td style={{ padding: 8 }}>{t.category}</td>
                <td style={{ padding: 8 }}>{t.priority}</td>
                <td style={{ padding: 8 }}>{t.sla_hours}h</td>
                <td style={{ padding: 8 }}>{t.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}
