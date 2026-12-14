# Project Instructions — Day 18 Ticket Service (FS10)

## Stack
- Backend: Python 3.12+, FastAPI, SQLAlchemy 2.0, Pydantic Settings, OpenTelemetry SDK
- Frontend: React 19, Vite, Nginx (multi-stage container)
- Database: PostgreSQL 16 (Docker Compose) / SQLite (local tests & dev)
- CI/CD & Tooling: GitHub Actions, Docker Compose, Ruff, Pytest, Pytest-Cov

## Commands
- Backend tests & coverage: `pytest -v --cov=app --cov-report=term-missing` (inside `backend/`)
- Linter & format check: `ruff check .` and `ruff format --check .` (inside `backend/`)
- Run API locally: `uvicorn app.main:app --host 0.0.0.0 --port 8000` (inside `backend/`)
- Validate Compose stack: `docker compose config` and `docker compose up --build -d`

## Conventions & Constraints
- Never commit `.env` files, API keys, or real credentials; document all variables in `.env.example`.
- Validate required configuration at startup (`SECRET_KEY`, `DATABASE_URL`) so missing env vars fail fast.
- Every LLM call must emit an OpenTelemetry span (`llm.latency_ms`, `llm.input_tokens`, `llm.output_tokens`, `llm.cost_usd`), mask PII (emails/phones), and fall back gracefully to manual triage on error.
- Keep `/health` checking critical dependencies (database connectivity) and return HTTP 503 if degraded.
- All changes require passing `ruff` and `pytest` before commit/PR merge.
