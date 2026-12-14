"""Tests for ticket CRUD, PII masking, AI triage, and graceful fallback."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.llm_triage import mask_pii


def test_mask_pii_redacts_email_and_phone() -> None:
    """PII masking redacts email addresses and phone numbers before LLM processing."""
    text = "Contact alice.dev@example.com or +1 555-234-5678 for VPN reset."
    masked, changed = mask_pii(text)
    assert changed is True
    assert "alice.dev@example.com" not in masked
    assert "555-234-5678" not in masked
    assert "[REDACTED_EMAIL]" in masked
    assert "[REDACTED_PHONE]" in masked


def test_create_and_triage_ticket_sets_sla_and_lists(client: TestClient) -> None:
    """POST /api/tickets/triage classifies ticket, assigns SLA, and persists it."""
    res = client.post(
        "/api/tickets/triage",
        json={
            "title": "Urgent SSO login outage for team",
            "description": "Users cannot login since 09:00 UTC. Email admin@company.com.",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["ticket"]["category"] == "access"
    assert data["ticket"]["priority"] == "critical"
    assert data["ticket"]["sla_hours"] == 4
    assert data["fallback_used"] is False
    assert data["input_tokens"] > 0
    assert data["output_tokens"] > 0
    assert data["cost_usd"] > 0

    list_res = client.get("/api/tickets")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1


def test_triage_falls_back_gracefully_when_llm_fails(client: TestClient) -> None:
    """Simulated LLM outage triggers safe manual fallback rather than returning 500."""
    res = client.post(
        "/api/tickets/triage",
        json={
            "title": "Laptop dock display flickering",
            "description": "External monitor flickers every few minutes.",
            "simulate_llm_failure": True,
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["fallback_used"] is True
    assert data["ticket"]["triage_mode"] == "manual_fallback"
    assert data["cost_usd"] == 0.0


def test_update_ticket_status_and_missing_ticket_404(client: TestClient) -> None:
    """PATCH updates valid ticket status and returns 404 for nonexistent IDs."""
    created = client.post(
        "/api/tickets/triage",
        json={"title": "Need monitor cable", "description": "HDMI cable missing at desk B4."},
    ).json()
    ticket_id = created["ticket"]["id"]

    patch_res = client.patch(f"/api/tickets/{ticket_id}/status", json={"status": "resolved"})
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "resolved"

    missing = client.patch("/api/tickets/9999/status", json={"status": "closed"})
    assert missing.status_code == 404
