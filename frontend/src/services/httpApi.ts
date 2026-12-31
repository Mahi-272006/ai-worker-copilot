import type { HealthResponse } from '../backendTypes';
import type { WorkerApi } from './api';
import { apiClient } from './client';
import { evidenceApi } from './evidence';
import { supervisorApi } from './supervisor';
import { taskApi } from './tasks';

/** Live API services. Callers supply the worker UUID explicitly. */
export const liveApi = {
  tasks: taskApi,
  evidence: evidenceApi,
  supervisor: supervisorApi,
  health: () => apiClient.get<HealthResponse>('/api/health'),
};

// The existing UI still uses the demo Snapshot contract. Keep live mode
// unavailable until that UI is connected to the typed services.
const requiresIntegration = async (): Promise<never> => {
  throw new Error('Live task UI is not connected yet. The typed API services require a worker UUID.');
};

export const unavailableLegacyLiveApi: WorkerApi = {
  getSnapshot: requiresIntegration,
  sendMessage: requiresIntegration,
  uploadEvidence: requiresIntegration,
  removeEvidence: requiresIntegration,
  startTask: requiresIntegration,
  submitTask: requiresIntegration,
  markRead: requiresIntegration,
};
