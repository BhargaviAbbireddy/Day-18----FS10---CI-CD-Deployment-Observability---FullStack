"""AI ticket triage service with PII masking, fallback, and OpenTelemetry tracing."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

import httpx
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from app.config import get_settings
from app.observability import log_structured
from app.schemas import TriageResult

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4})")

SLA_BY_PRIORITY = {
    "critical": 4,
    "high": 8,
    "medium": 24,
    "low": 72,
}

# Representative token pricing ($ per 1M tokens) for cost tracking
MODEL_INPUT_COST_PER_M = 0.15
MODEL_OUTPUT_COST_PER_M = 0.60


@dataclass(frozen=True)
class TriageExecution:
    """Output and telemetry metadata from running ticket triage."""

    result: TriageResult
    triage_mode: str
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float
    fallback_used: bool
    pii_masked: bool


def mask_pii(text: str) -> tuple[str, bool]:
    """Redact email addresses and phone numbers before sending text to an LLM."""
    masked = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    masked = PHONE_RE.sub("[REDACTED_PHONE]", masked)
    return masked, masked != text


def calculate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    """Estimate LLM call cost in USD from token usage."""
    raw = input_tokens * MODEL_INPUT_COST_PER_M + output_tokens * MODEL_OUTPUT_COST_PER_M
    return round(raw / 1_000_000, 6)


def _deterministic_rule_triage(title: str, description: str) -> TriageResult:
    """Deterministic structured triage used in local/CI mode without external API keys."""
    combined = f"{title} {description}".lower()
    if any(word in combined for word in ("outage", "down", "urgent", "crash", "cannot login")):
        priority = "critical"
    elif any(word in combined for word in ("vpn", "password", "error", "slow", "blocked")):
        priority = "high"
    elif any(word in combined for word in ("laptop", "monitor", "keyboard", "dock")):
        priority = "medium"
    else:
        priority = "low"

    if any(word in combined for word in ("login", "password", "sso", "mfa", "access")):
        category = "access"
    elif any(word in combined for word in ("vpn", "wifi", "network", "dns")):
        category = "network"
    elif any(word in combined for word in ("laptop", "monitor", "printer", "hardware")):
        category = "hardware"
    elif any(word in combined for word in ("invoice", "billing", "refund")):
        category = "billing"
    elif any(word in combined for word in ("bug", "crash", "install", "software", "app")):
        category = "software"
    else:
        category = "general"

    reply = (
        f"Ticket categorized under '{category}' with '{priority}' priority. "
        f"Assigned to support queue (target SLA {SLA_BY_PRIORITY[priority]}h)."
    )
    return TriageResult(category=category, priority=priority, suggested_reply=reply)


def _call_openai_chat(
    title: str,
    description: str,
    timeout_s: float,
    model: str,
    api_key: str,
) -> tuple[TriageResult, int, int]:
    """Call OpenAI-compatible Chat Completions API with strict JSON schema validation."""
    prompt = (
        "Classify this IT support ticket into JSON with keys "
        "category (access|hardware|network|software|billing|general), "
        "priority (low|medium|high|critical), and suggested_reply.\n"
        f"Title: {title}\nDescription: {description}"
    )
    response = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
        },
        timeout=timeout_s,
    )
    response.raise_for_status()
    payload = response.json()
    content = payload["choices"][0]["message"]["content"]
    parsed = TriageResult.model_validate(json.loads(content))
    usage = payload.get("usage", {})
    return parsed, int(usage.get("prompt_tokens", 120)), int(usage.get("completion_tokens", 48))


def run_ai_triage(
    title: str,
    description: str,
    request_id: str,
    simulate_failure: bool = False,
) -> TriageExecution:
    """Execute ticket triage inside an OpenTelemetry span with PII masking and fallback."""
    settings = get_settings()
    tracer = trace.get_tracer(settings.otel_service_name)
    safe_title, title_masked = mask_pii(title)
    safe_desc, desc_masked = mask_pii(description)
    pii_masked = title_masked or desc_masked

    start = time.perf_counter()
    with tracer.start_as_current_span("llm.triage_classification") as span:
        span.set_attribute("llm.provider", settings.llm_provider)
        span.set_attribute("llm.model", settings.llm_model)
        span.set_attribute("llm.pii_masked", pii_masked)

        try:
            if simulate_failure:
                raise TimeoutError("Simulated upstream LLM timeout")

            if settings.llm_provider == "openai" and settings.llm_api_key:
                result, in_tokens, out_tokens = _call_openai_chat(
                    safe_title,
                    safe_desc,
                    settings.llm_timeout_seconds,
                    settings.llm_model,
                    settings.llm_api_key,
                )
            else:
                time.sleep(0.015)
                result = _deterministic_rule_triage(safe_title, safe_desc)
                in_tokens = max(45, len(f"{safe_title} {safe_desc}".split()) * 2 + 30)
                out_tokens = max(28, len(result.suggested_reply.split()) * 2)

            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            cost_usd = calculate_cost_usd(in_tokens, out_tokens)
            span.set_attribute("llm.latency_ms", latency_ms)
            span.set_attribute("llm.input_tokens", in_tokens)
            span.set_attribute("llm.output_tokens", out_tokens)
            span.set_attribute("llm.total_tokens", in_tokens + out_tokens)
            span.set_attribute("llm.cost_usd", cost_usd)
            span.set_attribute("llm.fallback_used", False)

            log_structured(
                event="llm_triage_completed",
                request_id=request_id,
                llm_model=settings.llm_model,
                latency_ms=latency_ms,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                cost_usd=cost_usd,
                pii_masked=pii_masked,
            )
            return TriageExecution(
                result=result,
                triage_mode="ai",
                latency_ms=latency_ms,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                cost_usd=cost_usd,
                fallback_used=False,
                pii_masked=pii_masked,
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.set_attribute("llm.latency_ms", latency_ms)
            span.set_attribute("llm.input_tokens", 0)
            span.set_attribute("llm.output_tokens", 0)
            span.set_attribute("llm.total_tokens", 0)
            span.set_attribute("llm.cost_usd", 0.0)
            span.set_attribute("llm.fallback_used", True)

            log_structured(
                event="llm_triage_fallback",
                level="WARNING",
                request_id=request_id,
                reason=f"{type(exc).__name__}: {exc}",
                latency_ms=latency_ms,
                cost_usd=0.0,
            )
            fallback_result = TriageResult(
                category="general",
                priority="medium",
                suggested_reply=(
                    "Manual triage required: automated AI triage temporarily unavailable."
                ),
            )
            return TriageExecution(
                result=fallback_result,
                triage_mode="manual_fallback",
                latency_ms=latency_ms,
                input_tokens=0,
                output_tokens=0,
                cost_usd=0.0,
                fallback_used=True,
                pii_masked=pii_masked,
            )
