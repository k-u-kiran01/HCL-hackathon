# Autonomous Incident War Room Agent

An enterprise-grade modular monolith for autonomous incident triage, parallel multi-agent investigation, evidence-backed Root Cause Analysis (RCA), policy-validated remediation with mandatory Human-in-the-Loop (HITL) approval, controlled sandbox execution, recovery verification, stakeholder communication, and continuous incident learning.

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL, ChromaDB, Backend, and Frontend:
   ```bash
   docker compose up --build
   ```
3. Verify readiness:
   - Health: `GET http://localhost:8000/health`
   - Metrics: `GET http://localhost:8000/metrics`
   - OpenAPI Docs: `GET http://localhost:8000/docs`

## Local Backend Development

```bash
cd backend
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --reload --port 8000
```

## Running Tests

```bash
cd backend
pytest tests/core
```
