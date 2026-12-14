"""FastAPI application entrypoint with CI-ready health, triage, and OpenTelemetry endpoints."""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse
from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings, redacted_env_summary, validate_startup_config
from app.dashboard import render_dashboard_html
from app.database import check_database_health, get_db, get_session_factory, init_db
from app.llm_triage import SLA_BY_PRIORITY, run_ai_triage
from app.models import TelemetryRecord, Ticket
from app.observability import (
    build_observability_summary,
    format_prometheus_metrics,
    get_current_trace_ids,
    instrument_fastapi_app,
    log_structured,
    setup_telemetry,
)
from app.schemas import (
    HealthResponse,
    ObservabilitySummary,
    TicketCreate,
    TicketResponse,
    TicketStatusUpdate,
    TriageResponse,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Validate configuration, initialize database schema, and set up OpenTelemetry."""
    settings = validate_startup_config()
    setup_telemetry(settings.otel_service_name)
    init_db()
    log_structured(event="service_started", app_env=settings.app_env, version=settings.app_version)
    yield
    log_structured(event="service_stopping")


app = FastAPI(
    title="FS10 Ticket Service — Day 18 CI/CD & Observability",
    version="1.8.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

instrument_fastapi_app(app)

DbSession = Annotated[Session, Depends(get_db)]


@app.middleware("http")
async def request_observability_middleware(request: Request, call_next) -> Response:
    """Attach request ID, measure latency, emit structured logs, and persist request metrics."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    start = time.perf_counter()

    response = await call_next(request)
    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    trace_id, _ = get_current_trace_ids()
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Trace-ID"] = trace_id

    if not request.url.path.startswith(("/metrics", "/favicon.ico")):
        is_error = response.status_code >= 400
        log_structured(
            event="http_request",
            level="ERROR" if is_error else "INFO",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            latency_ms=latency_ms,
        )
        # Skip persisting passive health/dashboard polling unless it's an API route or error
        if request.url.path.startswith("/api") or is_error:
            try:
                session = get_session_factory()()
                try:
                    llm_meta = getattr(request.state, "llm_meta", None) or {}
                    record = TelemetryRecord(
                        request_id=request_id,
                        trace_id=trace_id,
                        endpoint=f"{request.method} {request.url.path}",
                        status_code=response.status_code,
                        is_error=is_error or bool(llm_meta.get("fallback_used")),
                        latency_ms=latency_ms,
                        llm_model=str(llm_meta.get("model", "")),
                        input_tokens=int(llm_meta.get("input_tokens", 0)),
                        output_tokens=int(llm_meta.get("output_tokens", 0)),
                        cost_usd=float(llm_meta.get("cost_usd", 0.0)),
                        fallback_used=bool(llm_meta.get("fallback_used", False)),
                    )
                    session.add(record)
                    session.commit()
                finally:
                    session.close()
            except Exception:
                pass
    return response


@app.get("/health", response_model=HealthResponse, tags=["Operations"])
def health_check(response: Response) -> HealthResponse:
    """Return service and database readiness; returns 503 if DB check fails."""
    settings = get_settings()
    db_ok, db_detail = check_database_health()
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="healthy" if db_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        checks={"database": db_detail, "config": "ok"},
        timestamp=datetime.now(UTC),
    )


@app.get("/api/config/check", tags=["Operations"])
def config_summary() -> dict[str, str]:
    """Expose non-sensitive configuration verification summary."""
    return redacted_env_summary()


@app.get("/api/tickets", response_model=list[TicketResponse], tags=["Tickets"])
def list_tickets(db: DbSession) -> list[Ticket]:
    """List support tickets newest first."""
    return list(db.execute(select(Ticket).order_by(Ticket.id.desc())).scalars().all())


@app.post(
    "/api/tickets/triage",
    response_model=TriageResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Tickets"],
)
def create_and_triage_ticket(
    payload: TicketCreate,
    request: Request,
    db: DbSession,
) -> TriageResponse:
    """Create a ticket, run AI triage inside an OpenTelemetry span, and store telemetry."""
    settings = get_settings()
    request_id = getattr(request.state, "request_id", uuid.uuid4().hex[:12])
    tracer = trace.get_tracer(settings.otel_service_name)

    with tracer.start_as_current_span("tickets.create_and_triage") as root_span:
        root_span.set_attribute("request.id", request_id)
        triage = run_ai_triage(
            title=payload.title,
            description=payload.description,
            request_id=request_id,
            simulate_failure=payload.simulate_llm_failure,
        )
        sla_hours = SLA_BY_PRIORITY[triage.result.priority]

        with tracer.start_as_current_span("db.save_ticket") as db_span:
            db_span.set_attribute("db.system", "sqlalchemy")
            ticket = Ticket(
                title=payload.title.strip(),
                description=payload.description.strip(),
                category=triage.result.category,
                priority=triage.result.priority,
                status="open",
                sla_hours=sla_hours,
                triage_mode=triage.triage_mode,
                suggested_reply=triage.result.suggested_reply,
            )
            db.add(ticket)
            db.commit()
            db.refresh(ticket)
            db_span.set_attribute("ticket.id", ticket.id)
            db_span.set_attribute("ticket.sla_hours", sla_hours)

        trace_id, _ = get_current_trace_ids()
        request.state.llm_meta = {
            "model": settings.llm_model,
            "input_tokens": triage.input_tokens,
            "output_tokens": triage.output_tokens,
            "cost_usd": triage.cost_usd,
            "fallback_used": triage.fallback_used,
        }

        return TriageResponse(
            ticket=TicketResponse.model_validate(ticket),
            trace_id=trace_id,
            request_id=request_id,
            llm_latency_ms=triage.latency_ms,
            input_tokens=triage.input_tokens,
            output_tokens=triage.output_tokens,
            cost_usd=triage.cost_usd,
            fallback_used=triage.fallback_used,
        )


@app.patch("/api/tickets/{ticket_id}/status", response_model=TicketResponse, tags=["Tickets"])
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    db: DbSession,
) -> Ticket:
    """Update the status of an existing ticket."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    ticket.status = payload.status
    db.commit()
    db.refresh(ticket)
    return ticket


@app.get("/observability/summary", response_model=ObservabilitySummary, tags=["Observability"])
def observability_summary(db: DbSession) -> ObservabilitySummary:
    """Return errors, p95 latency, daily LLM cost breakdown, recent traces, and logs."""
    return build_observability_summary(db)


@app.get("/metrics", response_class=PlainTextResponse, tags=["Observability"])
def prometheus_metrics(db: DbSession) -> str:
    """Expose Prometheus-formatted reliability and LLM cost metrics."""
    summary = build_observability_summary(db)
    return format_prometheus_metrics(summary)


@app.get("/dashboard", response_class=HTMLResponse, tags=["Observability"])
def observability_dashboard(db: DbSession) -> str:
    """Render HTML observability dashboard for errors, latency, daily LLM cost, and traces."""
    summary = build_observability_summary(db)
    _, db_status = check_database_health()
    return render_dashboard_html(summary, db_status)
