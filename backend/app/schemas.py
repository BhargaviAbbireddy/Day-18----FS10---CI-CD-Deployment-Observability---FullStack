"""Pydantic request/response schemas for tickets, health, and observability."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TicketCreate(BaseModel):
    """Payload to create and AI-triage a support ticket."""

    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=4000)
    simulate_llm_failure: bool = Field(
        default=False,
        description="Test flag to exercise graceful fallback when LLM API is unavailable.",
    )


class TicketStatusUpdate(BaseModel):
    """Payload to transition ticket status."""

    status: Literal["open", "in_progress", "resolved", "closed"]


class TicketResponse(BaseModel):
    """Serialized ticket returned by API routes."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    category: str
    priority: str
    status: str
    sla_hours: int
    triage_mode: str
    suggested_reply: str
    created_at: datetime


class TriageResult(BaseModel):
    """Structured output returned from LLM triage classification."""

    category: Literal["access", "hardware", "network", "software", "billing", "general"]
    priority: Literal["low", "medium", "high", "critical"]
    suggested_reply: str = Field(..., min_length=5, max_length=500)


class TriageResponse(BaseModel):
    """Combined ticket creation + trace telemetry response."""

    ticket: TicketResponse
    trace_id: str
    request_id: str
    llm_latency_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float
    fallback_used: bool


class HealthResponse(BaseModel):
    """Health & readiness payload checking app and critical dependencies."""

    status: Literal["healthy", "degraded"]
    service: str
    version: str
    checks: dict[str, str]
    timestamp: datetime


class DailyCostItem(BaseModel):
    """Daily aggregated LLM usage and cost."""

    date: str
    llm_calls: int
    total_tokens: int
    cost_usd: float


class ObservabilitySummary(BaseModel):
    """Aggregated error, latency, and daily LLM cost metrics for dashboard queries."""

    total_requests: int
    error_count: int
    error_rate_pct: float
    avg_latency_ms: float
    p95_latency_ms: float
    total_llm_calls: int
    total_tokens: int
    total_llm_cost_usd: float
    daily_breakdown: list[DailyCostItem]
    recent_logs: list[dict[str, object]]
    recent_spans: list[dict[str, object]]
