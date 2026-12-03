# Day 9 — Travel & Expense Review System (FastAPI Backend)

Python FastAPI backend and REST API contract for **Project 09 — Travel & Expense Review System** (`/api/claims`).

## Folder Structure

- `backend/app/` — FastAPI application (`main.py`, `auth.py`, `config.py`, `errors.py`, `schemas.py`, `routers/claims.py`, `services/claim_service.py`, `rules/claim_rules.py`, `data/claims_repo.py`)
- `backend/requirements.txt` — Python dependencies
- `backend/.env.example` — Environment variable template (copy to `backend/.env` locally; never commit `.env`)
- `docs/API.md` — Route contract, payloads, status codes, and error envelope
- `docs/evidence/requests.http` — Replayable HTTP requests with placeholder tokens
- `docs/evidence/api-checks.csv` — Repeatable API check results and row-count assertions
- `tests/test_claims.py` — Automated API unit/integration tests

## Setup & Startup Command

From `Task Implementation/Week 2/Day 9/backend/`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --port 3001
```

## Running Tests

From `Task Implementation/Week 2/Day 9/`:

```powershell
python -m unittest discover -s tests -v
```
