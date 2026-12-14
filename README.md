# Day 18 (FS10) — CI/CD, Deployment & Observability

Production-ready packaging, CI pipeline, containerized deployment, and OpenTelemetry observability for the **FS10 AI-Enabled Support Ticket Service**.

## Architecture
- **Backend (`backend/`)**: FastAPI + SQLAlchemy 2.0 + Pydantic Settings + OpenTelemetry SDK (`TracerProvider`, custom `RingBufferSpanExporter`, structured JSON logging correlated by `request_id` and `trace_id`).
- **Frontend (`frontend/`)**: React 19 + Vite SPA served via Nginx reverse proxy.
- **CI Pipeline (`.github/workflows/ci.yml`)**: Runs Ruff lint/format checks, Pytest + coverage gate (`>= 80%`), Vite build, `docker compose config`, and multi-stage Docker image builds on every PR to `main`.
- **Container Stack (`docker-compose.yml`)**: `db` (PostgreSQL 16) + `api` (multi-stage `uv` Python 3.12 non-root image) + `web` (multi-stage Node 22 -> Nginx Alpine).

## Quickstart (Local Python / Virtualenv)
```powershell
cd backend
..\.venv\Scripts\python.exe -m ruff check .
..\.venv\Scripts\python.exe -m pytest -v --cov=app --cov-report=term-missing
$env:DATABASE_URL="sqlite:///./local_dev.db"
$env:SECRET_KEY="local-dev-secret-key-min-32-chars"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open:
- Observability Dashboard: `http://127.0.0.1:8000/dashboard`
- Swagger API Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`
- Daily Cost & Latency Summary: `http://127.0.0.1:8000/observability/summary`

## Quickstart (Docker Compose from Clean Clone)
```bash
cp .env.example .env
docker compose up --build -d
curl http://localhost:8000/health
```

## Serverless Deployment (Azure Container Apps Reference)
1. Push built images (`fs-ticket-api`, `fs-ticket-web`) to Azure Container Registry (`az acr build` or CI push).
2. Store `SECRET_KEY`, `DATABASE_URL`, and `LLM_API_KEY` as Container App Secrets (backed by Azure Key Vault).
3. Configure HTTP ingress on port `8000` (API) / `80` (Web) with readiness probe `GET /health` and bind a custom domain with managed TLS certificate.
