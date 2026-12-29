import type { Snapshot } from '../types';
import type { WorkerApi } from './api';

/** Adapter for a FastAPI backend. Every route returns the fresh Snapshot. */
export function httpApi(base: string): WorkerApi {
  const call = async (path: string, init?: RequestInit): Promise<Snapshot> => {
    const res = await fetch(`${base}${path}`, { credentials: 'include', ...init });
    if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `Request failed (${res.status})`);
    return res.json();
  };
  const post = (path: string, body?: unknown) => call(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) });
  return {
    getSnapshot: () => call('/api/snapshot'),
    sendMessage: (id, text, via) => post(`/api/tasks/${id}/messages`, { text, via }), // LangGraph run happens here
    uploadEvidence: (id, requirementId, source) => {
      const body = new FormData();
      body.append('requirement_id', requirementId);
      if ('file' in source) body.append('file', source.file);
      else body.append('sample_id', source.sampleId);
      return call(`/api/tasks/${id}/evidence`, { method: 'POST', body });
    },
    removeEvidence: (id, evidenceId) => call(`/api/tasks/${id}/evidence/${evidenceId}`, { method: 'DELETE' }),
    startTask: (id) => post(`/api/tasks/${id}/start`),
    submitTask: (id) => post(`/api/tasks/${id}/submit`),
    markRead: (ids) => post('/api/notifications/read', { ids }),
  };
}
