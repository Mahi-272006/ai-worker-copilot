# AI for Every Worker: Worker Portal

## Run it
    npm install
    npm run dev        # http://localhost:5173
    npm run build      # type-check and production build

Needs Node 18 or newer. Data is in memory, so a page reload resets it.

## Try the main flow
1. Open TSK-2041 and type "Nameplate ho gaya, mark kar do". The assistant refuses to tick it.
2. Add evidence for the nameplate, choose "Serial differs from work order". A contradiction appears.
3. Upload "Clear sample" for the three remaining items. Submit Task unlocks.
4. Submit. The task goes to "Under review", never straight to approved.

## Structure
    src/types.ts              UI/backend contract
    src/services/api.ts       WorkerApi interface; picks mock or HTTP
    src/services/httpApi.ts   FastAPI adapter
    src/services/rules.ts     validation rules (move to the server)
    src/services/assistant.ts scripted replies (replace with LangGraph)
    src/services/mockBackend.ts
    src/state/store.tsx       app state and routing
    src/components, src/pages

## Connecting FastAPI
Set `VITE_API_URL=http://localhost:8000` in `.env.local`. Each route returns a `Snapshot` (see types.ts):

    GET    /api/snapshot
    POST   /api/tasks/{id}/start
    POST   /api/tasks/{id}/messages            {text, via}
    POST   /api/tasks/{id}/evidence            multipart: requirement_id, file | sample_id
    DELETE /api/tasks/{id}/evidence/{evidenceId}
    POST   /api/tasks/{id}/submit
    POST   /api/notifications/read             {ids}

The server must compute `task.evaluation` and re-check it on submit. Do not give the
LangGraph agent a tool that marks steps complete. It should read the evaluation and
let the rules engine change it.

The adapter sends cookies (`credentials: 'include'`), so enable CORS credentials for your origin.
Sign-in, authorization and persistence are not part of this prototype.

## Simulated in this prototype
- Voice recording (no microphone is used; a sample transcript is inserted)
- Photo/PDF reading: demo samples have scripted results; your own files stay "Needs Review"
- Assistant replies (keyword-based) and report generation
- Login/logout
