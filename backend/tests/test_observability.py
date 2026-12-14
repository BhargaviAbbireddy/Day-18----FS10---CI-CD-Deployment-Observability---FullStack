"""Tests for OpenTelemetry spans, structured JSON logs, metrics, and /dashboard."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.observability import RECENT_LOGS, SPAN_COLLECTOR


def test_otel_trace_and_structured_logs_capture_llm_latency_and_tokens(client: TestClient) -> None:
    """API triage call records OpenTelemetry spans with LLM latency, tokens, cost, and trace_id."""
    res = client.post(
        "/api/tickets/triage",
        headers={"X-Request-ID": "req-otel-001"},
        json={
            "title": "VPN drops every 5 minutes",
            "description": "Corporate VPN disconnects on macOS after sleep.",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert res.headers["X-Request-ID"] == "req-otel-001"
    assert len(body["trace_id"]) == 32

    spans = SPAN_COLLECTOR.recent(limit=20)
    span_names = {s["name"] for s in spans}
    assert "tickets.create_and_triage" in span_names
    assert "db.save_ticket" in span_names
    assert "llm.triage_classification" in span_names

    llm_span = next(s for s in spans if s["name"] == "llm.triage_classification")
    assert llm_span["trace_id"] == body["trace_id"]
    assert llm_span["attributes"]["llm.latency_ms"] >= 0
    assert llm_span["attributes"]["llm.input_tokens"] > 0
    assert llm_span["attributes"]["llm.output_tokens"] > 0
    assert llm_span["attributes"]["llm.cost_usd"] > 0

    matching_logs = [entry for entry in RECENT_LOGS if entry.get("request_id") == "req-otel-001"]
    assert any(entry["event"] == "llm_triage_completed" for entry in matching_logs)
    assert all(entry["trace_id"] == body["trace_id"] for entry in matching_logs)


def test_observability_summary_metrics_and_dashboard(client: TestClient) -> None:
    """Summary, metrics, and dashboard report errors, latency, and daily LLM cost."""
    client.post(
        "/api/tickets/triage",
        json={"title": "Printer offline", "description": "Floor 3 printer shows paper jam."},
    )
    client.post(
        "/api/tickets/triage",
        json={
            "title": "Forced fallback check",
            "description": "Trigger fallback error counter in observability.",
            "simulate_llm_failure": True,
        },
    )

    summary_res = client.get("/observability/summary")
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["total_requests"] >= 2
    assert summary["error_count"] >= 1
    assert summary["p95_latency_ms"] >= 0
    assert summary["total_llm_calls"] >= 2
    assert summary["total_llm_cost_usd"] > 0
    assert len(summary["daily_breakdown"]) == 1

    metrics_res = client.get("/metrics")
    assert metrics_res.status_code == 200
    assert "fs_http_requests_total" in metrics_res.text
    assert "fs_llm_cost_usd_total" in metrics_res.text

    dash_res = client.get("/dashboard")
    assert dash_res.status_code == 200
    assert "FS10 Ticket Service" in dash_res.text
    assert "Daily LLM Cost" in dash_res.text
