"""Structured JSON logging, OpenTelemetry tracing, and metrics aggregation."""

from __future__ import annotations

import json
import logging
import math
from collections import defaultdict, deque
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TelemetryRecord
from app.schemas import DailyCostItem, ObservabilitySummary


class RingBufferSpanExporter(SpanExporter):
    """In-memory OpenTelemetry SpanExporter capturing recent spans for inspection."""

    def __init__(self, maxlen: int = 100) -> None:
        self._spans: deque[dict[str, Any]] = deque(maxlen=maxlen)

    def export(self, spans: tuple[ReadableSpan, ...] | list[ReadableSpan]) -> SpanExportResult:
        """Record exported OpenTelemetry spans into the ring buffer."""
        for span in spans:
            if span.name.endswith((" http send", " http receive")):
                continue
            ctx = span.get_span_context()
            parent_id = f"{span.parent.span_id:016x}" if span.parent else None
            duration_ms = 0.0
            if span.start_time and span.end_time:
                duration_ms = round((span.end_time - span.start_time) / 1_000_000, 2)
            self._spans.append(
                {
                    "name": span.name,
                    "trace_id": f"{ctx.trace_id:032x}",
                    "span_id": f"{ctx.span_id:016x}",
                    "parent_span_id": parent_id,
                    "duration_ms": duration_ms,
                    "status": span.status.status_code.name,
                    "attributes": dict(span.attributes or {}),
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )
        return SpanExportResult.SUCCESS

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return newest spans up to limit."""
        return list(self._spans)[-limit:][::-1]

    def clear(self) -> None:
        """Clear recorded spans."""
        self._spans.clear()


SPAN_COLLECTOR = RingBufferSpanExporter(maxlen=150)
RECENT_LOGS: deque[dict[str, Any]] = deque(maxlen=150)
_TRACING_CONFIGURED = False


def setup_telemetry(service_name: str) -> trace.Tracer:
    """Initialize OpenTelemetry TracerProvider once for the service."""
    global _TRACING_CONFIGURED
    if not _TRACING_CONFIGURED:
        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(SimpleSpanProcessor(SPAN_COLLECTOR))
        trace.set_tracer_provider(provider)
        _TRACING_CONFIGURED = True
    return trace.get_tracer(service_name)


def instrument_fastapi_app(app: Any) -> None:
    """Attach OpenTelemetry FastAPI auto-instrumentation idempotently."""
    if not getattr(app.state, "otel_instrumented", False):
        FastAPIInstrumentor.instrument_app(app)
        app.state.otel_instrumented = True


def get_current_trace_ids() -> tuple[str, str]:
    """Return active (trace_id, span_id) hex strings, or zeroed IDs outside a span."""
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx and ctx.is_valid:
        return f"{ctx.trace_id:032x}", f"{ctx.span_id:016x}"
    return "0" * 32, "0" * 16


def get_logger(name: str = "fs-ticket-service") -> logging.Logger:
    """Configure and return a Python logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


APP_LOGGER = get_logger()


def log_structured(
    event: str,
    level: str = "INFO",
    request_id: str = "-",
    **fields: Any,
) -> dict[str, Any]:
    """Emit a structured JSON log line enriched with active OpenTelemetry trace IDs."""
    trace_id, span_id = get_current_trace_ids()
    payload: dict[str, Any] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": level.upper(),
        "service": "fs-ticket-service",
        "event": event,
        "request_id": request_id,
        "trace_id": trace_id,
        "span_id": span_id,
        **fields,
    }
    RECENT_LOGS.append(payload)
    log_fn = getattr(APP_LOGGER, level.lower(), APP_LOGGER.info)
    log_fn(json.dumps(payload, default=str))
    return payload


def _percentile(values: list[float], pct: float) -> float:
    """Compute percentile from sorted or unsorted latency samples."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def build_observability_summary(db: Session) -> ObservabilitySummary:
    """Query telemetry_records and assemble error, latency, and daily LLM cost metrics."""
    rows = db.execute(select(TelemetryRecord).order_by(TelemetryRecord.id.asc())).scalars().all()
    total_requests = len(rows)
    error_count = sum(1 for row in rows if row.is_error)
    latencies = [row.latency_ms for row in rows]
    avg_latency = round(sum(latencies) / total_requests, 2) if total_requests else 0.0
    p95_latency = _percentile(latencies, 95.0)
    error_rate = round((error_count / total_requests) * 100.0, 2) if total_requests else 0.0

    daily_map: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {"llm_calls": 0, "total_tokens": 0, "cost_usd": 0.0}
    )
    total_llm_calls = 0
    total_tokens = 0
    total_cost = 0.0

    for row in rows:
        if row.llm_model:
            day_key = row.timestamp.date().isoformat()
            tokens = row.input_tokens + row.output_tokens
            daily_map[day_key]["llm_calls"] += 1
            daily_map[day_key]["total_tokens"] += tokens
            daily_map[day_key]["cost_usd"] += row.cost_usd
            total_llm_calls += 1
            total_tokens += tokens
            total_cost += row.cost_usd

    daily_breakdown = [
        DailyCostItem(
            date=day,
            llm_calls=int(vals["llm_calls"]),
            total_tokens=int(vals["total_tokens"]),
            cost_usd=round(float(vals["cost_usd"]), 6),
        )
        for day, vals in sorted(daily_map.items(), reverse=True)
    ]

    return ObservabilitySummary(
        total_requests=total_requests,
        error_count=error_count,
        error_rate_pct=error_rate,
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        total_llm_calls=total_llm_calls,
        total_tokens=total_tokens,
        total_llm_cost_usd=round(total_cost, 6),
        daily_breakdown=daily_breakdown,
        recent_logs=list(RECENT_LOGS)[-20:][::-1],
        recent_spans=SPAN_COLLECTOR.recent(limit=30),
    )


def format_prometheus_metrics(summary: ObservabilitySummary) -> str:
    """Render key reliability and LLM cost metrics in Prometheus text format."""
    lines = [
        "# HELP fs_http_requests_total Total HTTP requests tracked.",
        "# TYPE fs_http_requests_total counter",
        f"fs_http_requests_total {summary.total_requests}",
        "# HELP fs_http_errors_total Total failed HTTP requests.",
        "# TYPE fs_http_errors_total counter",
        f"fs_http_errors_total {summary.error_count}",
        "# HELP fs_http_latency_p95_ms P95 request latency in milliseconds.",
        "# TYPE fs_http_latency_p95_ms gauge",
        f"fs_http_latency_p95_ms {summary.p95_latency_ms}",
        "# HELP fs_llm_calls_total Total LLM triage calls executed.",
        "# TYPE fs_llm_calls_total counter",
        f"fs_llm_calls_total {summary.total_llm_calls}",
        "# HELP fs_llm_tokens_total Total LLM input and output tokens.",
        "# TYPE fs_llm_tokens_total counter",
        f"fs_llm_tokens_total {summary.total_tokens}",
        "# HELP fs_llm_cost_usd_total Cumulative LLM API cost in USD.",
        "# TYPE fs_llm_cost_usd_total counter",
        f"fs_llm_cost_usd_total {summary.total_llm_cost_usd}",
    ]
    return "\n".join(lines) + "\n"
