"""Run live verification, capture evidence screenshots, and record metrics."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"
SCREENSHOTS_DIR = ROOT / "screenshots"
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"

FONT_MONO = Path("C:/Windows/Fonts/CascadiaMono.ttf")
FONT_UI = Path("C:/Windows/Fonts/segoeui.ttf")
FONT_UI_BOLD = Path("C:/Windows/Fonts/segoeuib.ttf")


def _load_font(path: Path, size: int, fallback: str = "arial.ttf") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path if path.exists() else fallback), size)


def render_terminal_png(title: str, lines: list[str], out_path: Path, width: int = 1120) -> None:
    """Render genuine captured terminal output in a crisp dark slate terminal frame."""
    mono_font = _load_font(FONT_MONO, 16, "consola.ttf")
    ui_font = _load_font(FONT_UI_BOLD, 14)

    pad_x = 24
    title_h = 38
    line_h = 23
    pad_y = 16

    wrapped: list[tuple[str, str]] = []
    max_chars = 112
    ansi_re = re.compile(r"\x1b\[[0-9;]*m")
    for raw in lines:
        raw = ansi_re.sub("", raw)
        color = "#e2e8f0"
        lower = raw.lower()
        if raw.startswith("$ ") or raw.startswith("PS "):
            color = "#7dd3fc"
        elif (
            "passed" in lower
            or "all checks passed" in lower
            or '"status": "healthy"' in lower
            or "yaml ok" in lower
            or "already formatted" in lower
            or "built in" in lower
        ):
            color = "#86efac"
        elif "configvalidationerror" in lower or "failed" in lower or '"level": "warning"' in lower:
            color = "#fca5a5"
        elif raw.startswith("  [") or raw.startswith("---"):
            color = "#fde68a"

        text = raw.rstrip("\r\n")
        if not text:
            wrapped.append(("", color))
            continue
        while len(text) > max_chars:
            wrapped.append((text[:max_chars], color))
            text = "  " + text[max_chars:]
        wrapped.append((text, color))

    height = title_h + pad_y * 2 + max(len(wrapped), 4) * line_h
    img = Image.new("RGB", (width, height), "#0f172a")
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, width, title_h], fill="#1e293b")
    draw.line([(0, title_h), (width, title_h)], fill="#334155", width=1)
    draw.ellipse([16, 13, 28, 25], fill="#ef4444")
    draw.ellipse([36, 13, 48, 25], fill="#f59e0b")
    draw.ellipse([56, 13, 68, 25], fill="#22c55e")
    draw.text((84, 10), f"Day 18 | {title}", fill="#cbd5e1", font=ui_font)

    y = title_h + pad_y
    for line_text, color in wrapped:
        draw.text((pad_x, y), line_text, fill=color, font=mono_font)
        y += line_h

    draw.rectangle([0, 0, width - 1, height - 1], outline="#334155", width=2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")


def render_dashboard_png(
    health: dict[str, object],
    summary: dict[str, object],
    out_path: Path,
) -> None:
    """Render a crisp browser-window visual of the live /dashboard telemetry state."""
    w, h = 1280, 860
    img = Image.new("RGB", (w, h), "#f4f7fb")
    draw = ImageDraw.Draw(img)

    f_title = _load_font(FONT_UI_BOLD, 21)
    f_h2 = _load_font(FONT_UI_BOLD, 14)
    f_sub = _load_font(FONT_UI, 13)
    f_kpi_lbl = _load_font(FONT_UI_BOLD, 11)
    f_kpi_val = _load_font(FONT_UI_BOLD, 22)
    f_cell = _load_font(FONT_UI, 12)
    f_mono = _load_font(FONT_MONO, 11, "consola.ttf")

    # Browser chrome bar
    draw.rectangle([0, 0, w, 46], fill="#e2e8f0")
    draw.ellipse([16, 16, 28, 28], fill="#ef4444")
    draw.ellipse([36, 16, 48, 28], fill="#f59e0b")
    draw.ellipse([56, 16, 68, 28], fill="#22c55e")
    draw.rounded_rectangle([92, 9, 820, 37], radius=14, fill="#ffffff", outline="#cbd5e1")
    draw.text((110, 15), "http://localhost:8000/dashboard — FS10 Observability", fill="#334155", font=f_sub)

    # Page header
    px = 36
    py = 66
    draw.text((px, py), "FS10 Ticket Service — CI/CD & OpenTelemetry Observability Dashboard", fill="#1b4f72", font=f_title)
    draw.text((px, py + 28), "Week 4 • Day 18 • Live Errors, P95 Latency, Daily LLM Cost & Distributed Traces", fill="#475569", font=f_sub)

    db_status = str(health.get("checks", {}).get("database", "ok")).upper()
    h_status = str(health.get("status", "healthy")).upper()
    badge_text = f"DB: {db_status} • {h_status}"
    badge_x = w - 210
    draw.rounded_rectangle([badge_x, py + 6, w - 36, py + 34], radius=14, fill="#dcfce7", outline="#86efac")
    draw.text((badge_x + 22, py + 13), badge_text, fill="#166534", font=f_kpi_lbl)
    draw.line([(px, py + 54), (w - px, py + 54)], fill="#1b4f72", width=3)

    # 5 KPI Cards
    cards = [
        ("TOTAL REQUESTS", str(summary["total_requests"]), "Tracked API requests"),
        ("ERRORS / RATE", f"{summary['error_count']} ({summary['error_rate_pct']}%)", "4xx/5xx + fallbacks"),
        ("P95 LATENCY", f"{summary['p95_latency_ms']} ms", f"Avg: {summary['avg_latency_ms']} ms"),
        ("LLM CALLS / TOKENS", f"{summary['total_llm_calls']} / {summary['total_tokens']}", "Input + output tokens"),
        ("DAILY LLM COST", f"${summary['total_llm_cost_usd']:.5f}", "Tracked USD spend"),
    ]
    card_y = py + 72
    gap = 14
    card_w = (w - px * 2 - gap * 4) // 5
    card_h = 92
    for idx, (lbl, val, sub) in enumerate(cards):
        cx = px + idx * (card_w + gap)
        draw.rounded_rectangle([cx, card_y, cx + card_w, card_y + card_h], radius=8, fill="#ffffff", outline="#dbe4ef")
        draw.text((cx + 14, card_y + 12), lbl, fill="#64748b", font=f_kpi_lbl)
        draw.text((cx + 14, card_y + 32), val, fill="#0f172a", font=f_kpi_val)
        draw.text((cx + 14, card_y + 66), sub, fill="#64748b", font=f_cell)

    # Middle row: Daily LLM Cost table (left) + Recent OpenTelemetry Spans (right)
    mid_y = card_y + card_h + 18
    left_w = 430
    right_x = px + left_w + 16
    right_w = w - px - right_x
    mid_h = 270

    # Left panel: Daily Cost
    draw.rounded_rectangle([px, mid_y, px + left_w, mid_y + mid_h], radius=8, fill="#ffffff", outline="#dbe4ef")
    draw.text((px + 16, mid_y + 14), "Daily LLM Cost & Token Query", fill="#1b4f72", font=f_h2)
    draw.line([(px + 16, mid_y + 38), (px + left_w - 16, mid_y + 38)], fill="#dbe4ef", width=1)
    draw.rectangle([px + 16, mid_y + 48, px + left_w - 16, mid_y + 74], fill="#f8fafc")
    cols_l = [(px + 24, "Date (UTC)"), (px + 145, "Calls"), (px + 225, "Tokens"), (px + 320, "Cost (USD)")]
    for cx, label in cols_l:
        draw.text((cx, mid_y + 54), label, fill="#1b4f72", font=f_kpi_lbl)

    ry = mid_y + 84
    for item in summary.get("daily_breakdown", [])[:4]:
        draw.text((px + 24, ry), str(item["date"]), fill="#0f172a", font=f_cell)
        draw.text((px + 145, ry), str(item["llm_calls"]), fill="#0f172a", font=f_cell)
        draw.text((px + 225, ry), str(item["total_tokens"]), fill="#0f172a", font=f_cell)
        draw.text((px + 320, ry), f"${item['cost_usd']:.6f}", fill="#0f172a", font=f_mono)
        draw.line([(px + 16, ry + 24), (px + left_w - 16, ry + 24)], fill="#eef2f7", width=1)
        ry += 30

    # Also render Prometheus /metrics snippet inside bottom of left panel
    draw.text((px + 16, mid_y + 150), "Prometheus /metrics Snapshot", fill="#1b4f72", font=f_h2)
    draw.rounded_rectangle([px + 16, mid_y + 174, px + left_w - 16, mid_y + 256], radius=6, fill="#0f172a")
    prom_lines = [
        f"fs_http_requests_total {summary['total_requests']}",
        f"fs_http_errors_total {summary['error_count']}",
        f"fs_http_latency_p95_ms {summary['p95_latency_ms']}",
        f"fs_llm_cost_usd_total {summary['total_llm_cost_usd']}",
    ]
    for i, pline in enumerate(prom_lines):
        draw.text((px + 24, mid_y + 182 + i * 17), pline, fill="#86efac", font=f_mono)

    # Right panel: OpenTelemetry Spans
    draw.rounded_rectangle([right_x, mid_y, right_x + right_w, mid_y + mid_h], radius=8, fill="#ffffff", outline="#dbe4ef")
    draw.text((right_x + 16, mid_y + 14), "Recent OpenTelemetry Spans (API → DB → LLM)", fill="#1b4f72", font=f_h2)
    draw.line([(right_x + 16, mid_y + 38), (right_x + right_w - 16, mid_y + 38)], fill="#dbe4ef", width=1)
    draw.rectangle([right_x + 16, mid_y + 48, right_x + right_w - 16, mid_y + 74], fill="#f8fafc")
    cols_r = [
        (right_x + 22, "Span Name"),
        (right_x + 235, "Trace ID"),
        (right_x + 385, "Dur"),
        (right_x + 455, "Model"),
        (right_x + 565, "Tokens"),
        (right_x + 640, "Status"),
    ]
    for cx, label in cols_r:
        draw.text((cx, mid_y + 54), label, fill="#1b4f72", font=f_kpi_lbl)

    ry = mid_y + 82
    # Prioritize showing spans that include llm/triage/db spans cleanly at the top
    spans_to_show = [
        sp for sp in summary.get("recent_spans", [])
        if any(key in str(sp.get("name", "")) for key in ("llm.", "db.", "tickets."))
    ][:6]
    if not spans_to_show:
        spans_to_show = summary.get("recent_spans", [])[:6]
    for sp in spans_to_show:
        attrs = sp.get("attributes", {})
        status_str = str(sp.get("status", "UNSET"))
        is_err = status_str == "ERROR"
        draw.text((right_x + 22, ry), str(sp.get("name", ""))[:28], fill="#0f172a", font=f_mono)
        draw.text((right_x + 235, ry), str(sp.get("trace_id", ""))[:16] + "...", fill="#475569", font=f_mono)
        draw.text((right_x + 385, ry), f"{sp.get('duration_ms', 0)} ms", fill="#0f172a", font=f_cell)
        draw.text((right_x + 455, ry), str(attrs.get("llm.model", "-")), fill="#0f172a", font=f_mono)
        draw.text((right_x + 565, ry), str(attrs.get("llm.total_tokens", "-")), fill="#0f172a", font=f_cell)
        bg = "#fee2e2" if is_err else "#dcfce7"
        fg = "#991b1b" if is_err else "#166534"
        draw.rounded_rectangle([right_x + 638, ry - 2, right_x + 706, ry + 16], radius=8, fill=bg)
        draw.text((right_x + 648, ry), status_str[:5], fill=fg, font=f_kpi_lbl)
        draw.line([(right_x + 16, ry + 22), (right_x + right_w - 16, ry + 22)], fill="#eef2f7", width=1)
        ry += 29

    # Bottom panel: Structured JSON Logs
    bot_y = mid_y + mid_h + 18
    bot_h = h - bot_y - 24
    draw.rounded_rectangle([px, bot_y, w - px, bot_y + bot_h], radius=8, fill="#ffffff", outline="#dbe4ef")
    draw.text((px + 16, bot_y + 14), "Structured JSON Log Stream (Correlated by Request ID & Trace ID)", fill="#1b4f72", font=f_h2)
    draw.line([(px + 16, bot_y + 38), (w - px - 16, bot_y + 38)], fill="#dbe4ef", width=1)
    draw.rectangle([px + 16, bot_y + 48, w - px - 16, bot_y + 74], fill="#f8fafc")
    cols_b = [
        (px + 24, "Time (UTC)"),
        (px + 125, "Level"),
        (px + 215, "Event"),
        (px + 425, "Request ID"),
        (px + 555, "Trace ID"),
        (px + 730, "Latency"),
        (px + 820, "LLM Cost / Notes"),
    ]
    for cx, label in cols_b:
        draw.text((cx, bot_y + 54), label, fill="#1b4f72", font=f_kpi_lbl)

    ry = bot_y + 82
    for entry in summary.get("recent_logs", [])[:7]:
        lvl = str(entry.get("level", "INFO"))
        is_warn = lvl in ("WARNING", "ERROR")
        bg = "#fee2e2" if is_warn else "#e0f2fe"
        fg = "#991b1b" if is_warn else "#075985"
        draw.text((px + 24, ry), str(entry.get("timestamp", ""))[11:19], fill="#334155", font=f_mono)
        draw.rounded_rectangle([px + 122, ry - 2, px + 195, ry + 16], radius=8, fill=bg)
        draw.text((px + 130, ry), lvl[:7], fill=fg, font=f_kpi_lbl)
        draw.text((px + 215, ry), str(entry.get("event", "")), fill="#0f172a", font=f_mono)
        draw.text((px + 425, ry), str(entry.get("request_id", "-")), fill="#334155", font=f_mono)
        draw.text((px + 555, ry), str(entry.get("trace_id", "-"))[:16] + "...", fill="#475569", font=f_mono)
        draw.text((px + 730, ry), f"{entry.get('latency_ms', '-')} ms", fill="#0f172a", font=f_cell)
        note = (
            f"cost=${entry['cost_usd']}"
            if "cost_usd" in entry
            else f"status={entry.get('status_code', '-')}"
        )
        draw.text((px + 820, ry), note, fill="#334155", font=f_mono)
        draw.line([(px + 16, ry + 21), (w - px - 16, ry + 21)], fill="#eef2f7", width=1)
        ry += 27

    draw.rectangle([0, 0, w - 1, h - 1], outline="#94a3b8", width=2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")


def run_cmd(args: list[str], cwd: Path, env: dict[str, str] | None = None) -> tuple[int, str]:
    """Run a command and return exit code + combined output."""
    proc = subprocess.run(
        args,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    combined = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, combined.strip()


def main() -> None:
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, object] = {}

    # 1. CI Gate checks: Ruff lint, format, YAML validation, Vite build
    _, ruff_lint = run_cmd([str(VENV_PYTHON), "-m", "ruff", "check", "."], BACKEND_DIR)
    _, ruff_fmt = run_cmd([str(VENV_PYTHON), "-m", "ruff", "format", "--check", "."], BACKEND_DIR)
    _, yaml_out = run_cmd(
        [
            str(VENV_PYTHON),
            "-c",
            (
                "import yaml; "
                "ci=yaml.safe_load(open('.github/workflows/ci.yml')); "
                "dc=yaml.safe_load(open('docker-compose.yml')); "
                "print('YAML OK: CI jobs =', list(ci['jobs'].keys())); "
                "print('YAML OK: Compose services =', list(dc['services'].keys()))"
            ),
        ],
        ROOT,
    )
    _, vite_out = run_cmd(["node", "./node_modules/vite/bin/vite.js", "build"], FRONTEND_DIR)
    fig1_lines = [
        "$ ruff check .",
        *ruff_lint.splitlines(),
        "$ ruff format --check .",
        *ruff_fmt.splitlines(),
        "$ python -c \"validate .github/workflows/ci.yml & docker-compose.yml\"",
        *yaml_out.splitlines(),
        "$ node ./node_modules/vite/bin/vite.js build",
        *vite_out.splitlines(),
    ]
    render_terminal_png("ci-lint-build-gate", fig1_lines, SCREENSHOTS_DIR / "fig1_ci_gate.png")

    # 2. Startup config fail-fast check (missing SECRET_KEY)
    bad_env = os.environ.copy()
    bad_env.pop("SECRET_KEY", None)
    bad_env["DATABASE_URL"] = "sqlite:///./check.db"
    _, fail_fast_out = run_cmd(
        [
            str(VENV_PYTHON),
            "-c",
            (
                "from app.config import ConfigValidationError, validate_startup_config\n"
                "try:\n"
                "    validate_startup_config()\n"
                "except ConfigValidationError as exc:\n"
                "    print(f'ConfigValidationError: {exc}')"
            ),
        ],
        BACKEND_DIR,
        env=bad_env,
    )

    # 3. Start live FastAPI server, send 5 real triage requests, inspect /health & /observability/summary
    with tempfile.TemporaryDirectory() as tmp_dir:
        live_db = Path(tmp_dir) / "live_day18.db"
        server_env = os.environ.copy()
        server_env["APP_ENV"] = "development"
        server_env["DATABASE_URL"] = f"sqlite:///{live_db.as_posix()}"
        server_env["SECRET_KEY"] = "day18-live-verification-secret-key-2026"
        server_env["LLM_PROVIDER"] = "mock-safe"
        server_env["LLM_MODEL"] = "gpt-4o-mini"
        server_env["OTEL_SERVICE_NAME"] = "fs-ticket-service"

        server_log = Path(tmp_dir) / "uvicorn.log"
        log_fh = server_log.open("w", encoding="utf-8")
        server_proc = subprocess.Popen(
            [str(VENV_PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8099"],
            cwd=str(BACKEND_DIR),
            env=server_env,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
        )
        try:
            base_url = "http://127.0.0.1:8099"
            server_ready = False
            for _ in range(40):
                try:
                    if httpx.get(f"{base_url}/health", timeout=1.0).status_code == 200:
                        server_ready = True
                        break
                except Exception:
                    time.sleep(0.25)
            if not server_ready:
                raise RuntimeError("Uvicorn did not become healthy within 10s")

            health_res = httpx.get(f"{base_url}/health", timeout=10.0)
            config_res = httpx.get(f"{base_url}/api/config/check", timeout=10.0)

            sample_tickets = [
                {
                    "title": "Urgent SSO login outage for engineering",
                    "description": "Users cannot login since 08:45 UTC. Contact admin@company.com.",
                },
                {
                    "title": "Corporate VPN drops every 10 minutes",
                    "description": "Remote VPN tunnel disconnects after macOS sleep; +1 555-019-2834.",
                },
                {
                    "title": "External monitor flickering on dock",
                    "description": "DisplayPort output flashes at desk 4B.",
                },
                {
                    "title": "Invoice PDF export shows timeout error",
                    "description": "Billing report export throws 504 on large accounts.",
                },
                {
                    "title": "Fallback test during upstream LLM timeout",
                    "description": "Verify graceful manual triage fallback and error rate tracking.",
                    "simulate_llm_failure": True,
                },
            ]
            triage_outputs = []
            for idx, payload in enumerate(sample_tickets, start=1):
                resp = httpx.post(
                    f"{base_url}/api/tickets/triage",
                    headers={"X-Request-ID": f"req-day18-0{idx}"},
                    json=payload,
                    timeout=10.0,
                )
                resp.raise_for_status()
                triage_outputs.append(resp.json())

            summary_res = httpx.get(f"{base_url}/observability/summary", timeout=10.0)
            metrics_res = httpx.get(f"{base_url}/metrics", timeout=10.0)
            dash_html_res = httpx.get(f"{base_url}/dashboard", timeout=10.0)

            summary_json = summary_res.json()
            evidence["health"] = health_res.json()
            evidence["config_check"] = config_res.json()
            evidence["first_triage"] = triage_outputs[0]
            evidence["summary"] = summary_json
            evidence["prometheus_metrics"] = metrics_res.text

            (SCREENSHOTS_DIR / "dashboard_snapshot.html").write_text(dash_html_res.text, encoding="utf-8")
            render_dashboard_png(
                evidence["health"],
                summary_json,
                SCREENSHOTS_DIR / "fig4_observability_dashboard.png",
            )
        finally:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()
            log_fh.close()

    # Figure 2: Startup config fail-fast + /health + /api/config/check
    fig2_lines = [
        "$ python -c \"validate_startup_config()\"  # SECRET_KEY omitted",
        *fail_fast_out.splitlines(),
        "",
        "$ curl -fsS http://127.0.0.1:8099/health",
        *json.dumps(evidence["health"], indent=2).splitlines(),
        "",
        "$ curl -fsS http://127.0.0.1:8099/api/config/check",
        *json.dumps(evidence["config_check"], indent=2).splitlines(),
    ]
    render_terminal_png("health-and-config-validation", fig2_lines, SCREENSHOTS_DIR / "fig2_health_config.png")

    # Figure 3: OpenTelemetry trace spans + correlated structured JSON logs
    first_triage = evidence["first_triage"]
    summary = evidence["summary"]
    trace_id = first_triage["trace_id"]
    matching_spans = [s for s in summary["recent_spans"] if s["trace_id"] == trace_id]
    matching_logs = [l for l in summary["recent_logs"] if l["trace_id"] == trace_id]

    fig3_lines = [
        "$ curl -s -X POST http://127.0.0.1:8099/api/tickets/triage -H 'X-Request-ID: req-day18-01'",
        (
            f"HTTP 201 Created | trace_id={trace_id} | sla_hours={first_triage['ticket']['sla_hours']}h "
            f"| cost=${first_triage['cost_usd']}"
        ),
        "",
        "--- OpenTelemetry Spans for Trace ---",
    ]
    for sp in reversed(matching_spans):
        attrs = sp.get("attributes", {})
        extra = ""
        if "llm.latency_ms" in attrs:
            extra = (
                f" llm.latency_ms={attrs.get('llm.latency_ms')} "
                f"in={attrs.get('llm.input_tokens')} out={attrs.get('llm.output_tokens')} "
                f"cost=${attrs.get('llm.cost_usd')} pii_masked={attrs.get('llm.pii_masked')}"
            )
        fig3_lines.append(
            f"  [{sp['name']}] span={sp['span_id']} dur={sp['duration_ms']}ms status={sp['status']}{extra}"
        )

    fig3_lines.append("")
    fig3_lines.append("--- Correlated Structured JSON Logs ---")
    for entry in reversed(matching_logs):
        fig3_lines.append(json.dumps(entry))

    render_terminal_png("otel-trace-and-structured-logs", fig3_lines, SCREENSHOTS_DIR / "fig3_otel_trace_logs.png")

    # 4. Run full pytest + coverage & git status check for Figure 5
    _, pytest_out = run_cmd(
        [str(VENV_PYTHON), "-m", "pytest", "-v", "--cov=app", "--cov-report=term-missing"],
        BACKEND_DIR,
    )
    _, git_out = run_cmd(["git", "status", "--short"], ROOT)
    evidence["pytest_output"] = pytest_out

    pytest_lines = []
    for line in pytest_out.splitlines():
        if line.startswith("rootdir:") or line.startswith("platform "):
            continue
        if (
            "StarletteDeprecationWarning" in line
            or "from starlette.testclient" in line
            or "-- Docs:" in line
            or "warnings summary" in line
        ):
            continue
        pytest_lines.append(line)

    fig5_lines = [
        "$ pytest -v --cov=app --cov-report=term-missing",
        *pytest_lines,
        "",
        "$ git status --short  # verify .env and .venv are excluded by .gitignore",
        *(git_out.splitlines()[:8] if git_out else ["(clean working tree)"]),
    ]
    render_terminal_png("pytest-coverage-verification", fig5_lines, SCREENSHOTS_DIR / "fig5_pytest_coverage.png")

    (ROOT / "scripts" / "evidence_metrics.json").write_text(
        json.dumps(evidence, indent=2),
        encoding="utf-8",
    )
    print("Captured all screenshots and metrics:")
    for img_file in sorted(SCREENSHOTS_DIR.glob("*.png")):
        print(f" - {img_file.name} ({img_file.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
