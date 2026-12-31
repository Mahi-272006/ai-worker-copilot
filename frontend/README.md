# AI for Every Worker — Worker Portal

## Run locally

Use Node 18 or newer. From `frontend`, run `npm install`, then `npm run dev`.
Run `npm run typecheck` and `npm run build` for static and production checks.

## Backend connection

Start FastAPI from `backend` with `python -m uvicorn app.main:app --port 8000` using the backend environment.
By default, Vite forwards `/api` to `http://127.0.0.1:8000`. Set
`VITE_DEV_API_TARGET` to change the development proxy target.
Alternatively, set `VITE_API_URL` to the backend origin for direct API requests.
For production builds, configure that origin or serve `/api` on the same origin.
Check connectivity with `GET /api/health` through the frontend origin.

The live task workspace uses the typed services in `src/services` and requires
an explicitly supplied worker UUID. For a local demo, create `frontend/.env.local`
with `VITE_DEMO_WORKER_ID` set to the actual worker UUID from your database:

```dotenv
VITE_DEMO_WORKER_ID=<actual-worker-uuid>
```

Restart Vite after changing the file. If the value is missing or is not a UUID,
the worker identity unavailable state is shown and no worker task request is made.
This is a local demo setting, not an authenticated identity. Vite exposes `VITE_`
values to the browser, including in production builds. Do not use this mechanism
as a production identity or put secrets in it.

The older snapshot-based screens and mock services remain available for the
prototype when no `VITE_API_URL` is configured. Their scripted responses and
sample tasks are for demonstration only. They do not represent backend records.
