"""Server-rendered Observability Dashboard HTML view at /dashboard."""

from __future__ import annotations

import html

from app.schemas import ObservabilitySummary


def _format_span_row(span: dict[str, object]) -> str:
    attrs = span.get("attributes") if isinstance(span.get("attributes"), dict) else {}
    model = html.escape(str(attrs.get("llm.model", "-")))
    tokens = html.escape(str(attrs.get("llm.total_tokens", "-")))
    status_val = str(span.get("status", "UNSET"))
    badge_cls = "badge-ok" if status_val != "ERROR" else "badge-err"
    name = html.escape(str(span.get("name", "")))
    trace_short = html.escape(str(span.get("trace_id", ""))[:16])
    duration = span.get("duration_ms", 0)
    return (
        f"<tr>"
        f'<td class="mono">{name}</td>'
        f'<td class="mono">{trace_short}...</td>'
        f"<td>{duration} ms</td>"
        f'<td class="mono">{model}</td>'
        f"<td>{tokens}</td>"
        f'<td><span class="badge {badge_cls}">{html.escape(status_val)}</span></td>'
        f"</tr>"
    )


def _format_log_row(entry: dict[str, object]) -> str:
    ts = html.escape(str(entry.get("timestamp", ""))[11:19])
    level = str(entry.get("level", "INFO"))
    badge_cls = "badge-err" if level in ("ERROR", "WARNING") else "badge-info"
    event = html.escape(str(entry.get("event", "")))
    req_id = html.escape(str(entry.get("request_id", "-"))[:12])
    trace_short = html.escape(str(entry.get("trace_id", "-"))[:16])
    latency = html.escape(str(entry.get("latency_ms", "-")))
    return (
        f"<tr>"
        f'<td class="mono">{ts}</td>'
        f'<td><span class="badge {badge_cls}">{html.escape(level)}</span></td>'
        f'<td class="mono">{event}</td>'
        f'<td class="mono">{req_id}</td>'
        f'<td class="mono">{trace_short}...</td>'
        f"<td>{latency}</td>"
        f"</tr>"
    )


def render_dashboard_html(summary: ObservabilitySummary, db_status: str) -> str:
    """Render HTML observability dashboard for errors, latency, daily LLM cost, and traces."""
    daily_rows = (
        "".join(
            f"<tr><td>{html.escape(item.date)}</td><td>{item.llm_calls}</td>"
            f"<td>{item.total_tokens:,}</td><td>${item.cost_usd:.6f}</td></tr>"
            for item in summary.daily_breakdown
        )
        or '<tr><td colspan="4" class="empty">No LLM calls recorded yet.</td></tr>'
    )

    span_rows = (
        "".join(_format_span_row(s) for s in summary.recent_spans[:8])
        or '<tr><td colspan="6" class="empty">No spans recorded yet.</td></tr>'
    )
    log_rows = (
        "".join(_format_log_row(entry) for entry in summary.recent_logs[:8])
        or '<tr><td colspan="6" class="empty">No structured logs recorded yet.</td></tr>'
    )

    health_cls = "badge-ok" if db_status == "ok" else "badge-err"
    health_label = "HEALTHY" if db_status == "ok" else "DEGRADED"
    db_badge_text = f"DB: {html.escape(db_status.upper())} • {health_label}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Day 18 Observability Dashboard — FS10 Ticket Service</title>
  <style>
    :root {{
      --bg: #f4f7fb; --card: #ffffff; --ink: #0f172a; --muted: #475569;
      --accent: #1b4f72; --border: #dbe4ef; --ok-bg: #dcfce7; --ok-fg: #166534;
      --err-bg: #fee2e2; --err-fg: #991b1b; --info-bg: #e0f2fe; --info-fg: #075985;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 24px; background: var(--bg); color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}
    .container {{ max-width: 1180px; margin: 0 auto; }}
    .header {{
      display: flex; justify-content: space-between; align-items: center;
      border-bottom: 3px solid var(--accent); padding-bottom: 12px; margin-bottom: 20px;
    }}
    .header h1 {{ margin: 0; font-size: 22px; color: var(--accent); }}
    .subtitle {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
    .kpi-grid {{
      display: grid; grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 14px; margin-bottom: 20px;
    }}
    .kpi {{
      background: var(--card); border: 1px solid var(--border); border-radius: 8px;
      padding: 14px 16px; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }}
    .kpi-label {{
      font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em;
    }}
    .kpi-val {{ font-size: 24px; font-weight: 700; margin-top: 6px; color: var(--ink); }}
    .kpi-sub {{ font-size: 12px; color: var(--muted); margin-top: 4px; }}
    .grid-2 {{
      display: grid; grid-template-columns: 1fr 1.6fr; gap: 16px; margin-bottom: 16px;
    }}
    .panel {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 8px; padding: 16px; margin-bottom: 16px;
    }}
    .panel h2 {{
      margin: 0 0 12px 0; font-size: 15px; color: var(--accent);
      border-bottom: 1px solid var(--border); padding-bottom: 8px;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
    th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #eef2f7; }}
    th {{ background: #f8fafc; color: var(--accent); font-weight: 600; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 11.5px; }}
    .badge {{
      display: inline-block; padding: 2px 8px; border-radius: 999px;
      font-size: 11px; font-weight: 600;
    }}
    .badge-ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
    .badge-err {{ background: var(--err-bg); color: var(--err-fg); }}
    .badge-info {{ background: var(--info-bg); color: var(--info-fg); }}
    .empty {{ text-align: center; color: var(--muted); padding: 16px; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <h1>FS10 Ticket Service — CI/CD &amp; OpenTelemetry Observability Dashboard</h1>
        <div class="subtitle">
          Week 4 • Day 18 • Errors, Latency, Daily LLM Cost &amp; Distributed Traces
        </div>
      </div>
      <div><span class="badge {health_cls}">{db_badge_text}</span></div>
    </div>
    <div class="kpi-grid">
      <div class="kpi">
        <div class="kpi-label">Total Requests</div>
        <div class="kpi-val">{summary.total_requests}</div>
        <div class="kpi-sub">Tracked API requests</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Errors / Rate</div>
        <div class="kpi-val">{summary.error_count} ({summary.error_rate_pct}%)</div>
        <div class="kpi-sub">HTTP 4xx/5xx + fallbacks</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">P95 Latency</div>
        <div class="kpi-val">{summary.p95_latency_ms} ms</div>
        <div class="kpi-sub">Avg: {summary.avg_latency_ms} ms</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">LLM Calls &amp; Tokens</div>
        <div class="kpi-val">{summary.total_llm_calls} / {summary.total_tokens:,}</div>
        <div class="kpi-sub">Input + output tokens</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Daily LLM Cost</div>
        <div class="kpi-val">${summary.total_llm_cost_usd:.5f}</div>
        <div class="kpi-sub">Tracked USD spend</div>
      </div>
    </div>
    <div class="grid-2">
      <div class="panel">
        <h2>Daily LLM Cost &amp; Token Query</h2>
        <table>
          <thead>
            <tr><th>Date (UTC)</th><th>LLM Calls</th><th>Total Tokens</th><th>Cost (USD)</th></tr>
          </thead>
          <tbody>{daily_rows}</tbody>
        </table>
      </div>
      <div class="panel">
        <h2>Recent OpenTelemetry Spans (API → DB → LLM)</h2>
        <table>
          <thead>
            <tr>
              <th>Span</th><th>Trace ID</th><th>Duration</th>
              <th>Model</th><th>Tokens</th><th>Status</th>
            </tr>
          </thead>
          <tbody>{span_rows}</tbody>
        </table>
      </div>
    </div>
    <div class="panel">
      <h2>Structured JSON Log Stream (Correlated by Request ID &amp; Trace ID)</h2>
      <table>
        <thead>
          <tr>
            <th>Time</th><th>Level</th><th>Event</th>
            <th>Request ID</th><th>Trace ID</th><th>Latency (ms)</th>
          </tr>
        </thead>
        <tbody>{log_rows}</tbody>
      </table>
    </div>
  </div>
</body>
</html>"""
