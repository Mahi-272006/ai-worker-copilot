# AI for Every Worker

The repository contains the React/Vite worker portal and an initial FastAPI/SQLAlchemy data foundation.

## Current scope

The frontend remains in its original in-memory demo mode. The backend currently exposes only GET /api/health and Swagger at /docs. Worker-facing APIs and authentication are incomplete. Do not set VITE_API_URL yet. The existing HTTP adapter expects a full snapshot and later-phase operations that are not implemented.

The data model separates workers, versioned task templates, assignments, task instances, checklist items, instance progress and notifications. Assignments reference a specific template version. Create a new template row and new checklist items for each revision. Existing versions should remain unchanged.

## Backend setup (PowerShell)

Install Python 3.11 or newer and provision a PostgreSQL database. From the repository root run:

    Set-Location backend
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    Copy-Item .env.example .env
    # Edit .env to use your local PostgreSQL connection.
    .\.venv\Scripts\python.exe -m alembic upgrade head
    .\.venv\Scripts\python.exe -m app.seed
    .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

Swagger is at http://localhost:8000/docs. The seed creates synthetic development data and skips insertion when its example employee ID already exists.

Run tests from the backend directory:

    .\.venv\Scripts\python.exe -m pytest -q

To include PostgreSQL integration tests after applying migrations, run:

    $env:RUN_POSTGRES_TESTS = "1"
    .\.venv\Scripts\python.exe -m pytest -q
    Remove-Item Env:RUN_POSTGRES_TESTS

The PostgreSQL test uses a transaction and rolls back its test records.

## Frontend

From the repository root, in a separate terminal:

    Set-Location frontend
    npm ci
    npm run dev

Open http://localhost:5173. Run npm run build for the production build.

## Integration mapping

| Screen | Backend data |
| --- | --- |
| Home and My Tasks | Worker, assigned task instances, template and assignment dates |
| Workspace checklist | Versioned checklist items and instance progress |
| Profile | Worker name, role, employee ID and region |
| Notifications | Worker notifications and read state |
| Assistant, evidence and submissions | Deferred beyond this foundation |

The prototype derives progress from simulated evidence evaluation. The foundation stores checklist progress independently. The prototype logout and sign-in are simulated. Worker-facing integration requires an authenticated API and an adapter for the new resource schemas. No AI, OCR, voice or evidence processing is implemented.
