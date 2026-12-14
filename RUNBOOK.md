# Operations Runbook — FS10 Ticket Service

## 1. Starting & Stopping the Stack
1. Copy the environment template and set real secrets (never commit `.env`):
   ```bash
   cp .env.example .env
   ```
2. Start all services (`db`, `api`, `web`) with Docker Compose:
   ```bash
   docker compose up --build -d
   ```
3. Verify service status and healthchecks:
   ```bash
   docker compose ps
   curl -fsS http://localhost:8000/health
   ```
4. Stop or restart a specific service:
   ```bash
   docker compose restart api
   docker compose down          # stops containers, preserves pgdata volume
   ```

## 2. Where Logs, Metrics & Traces Live
- **Application structured JSON logs**:
  - Docker Compose: `docker compose logs -f api` (JSON lines include `timestamp`, `level`, `request_id`, `trace_id`, `span_id`, `event`, `latency_ms`, `cost_usd`).
  - Live log & span stream UI: `http://localhost:8000/dashboard` (or `http://localhost:3000/dashboard` through Nginx).
- **Health & Readiness**: `GET /health` returns HTTP `200` (`status: healthy`) when the app and PostgreSQL/SQLite `SELECT 1` check succeed, or HTTP `503` (`status: degraded`) if the database is unreachable.
- **Prometheus Metrics**: `GET /metrics` exposes `fs_http_requests_total`, `fs_http_errors_total`, `fs_http_latency_p95_ms`, `fs_llm_calls_total`, `fs_llm_tokens_total`, and `fs_llm_cost_usd_total`.
- **Daily LLM Cost & Error Query**: `GET /observability/summary` returns JSON metrics grouped by UTC day (`date`, `llm_calls`, `total_tokens`, `cost_usd`) plus `error_rate_pct` and `p95_latency_ms`.

## 3. Secrets & Startup Configuration Failures
- Required variables validated at startup (`backend/app/config.py`): `DATABASE_URL`, `SECRET_KEY` (>= 16 chars, non-placeholder in production), and `LLM_API_KEY` (when `LLM_PROVIDER=openai`).
- If deployment fails immediately with `ConfigValidationError`, inspect missing secret bindings in GitHub Actions Secrets / Azure Container Apps Key Vault references without printing secret values.
- **Key rotation**: Update `SECRET_KEY` or `LLM_API_KEY` in the secret store, then run `docker compose up -d --force-recreate api`.

## 4. Incident Triage & Rollback
1. **High error rate / LLM outage**: Confirm whether `llm_triage_fallback` warnings appear in logs. The service automatically degrades to `manual_fallback` instead of failing ticket submissions.
2. **Database degraded (`/health` -> 503)**: Inspect `docker compose logs db`, confirm `pg_isready`, and verify `DATABASE_URL` credentials.
3. **Rollback**: Redeploy the previous tagged Docker image (`git checkout <last-good-tag>` or pin previous image SHA in Container Apps) and re-check `/health`.
