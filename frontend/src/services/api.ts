import type { Snapshot } from '../types';
import { mockApi } from './mockBackend';
import { unavailableLegacyLiveApi } from './httpApi';

export type UploadSource = { file: File } | { sampleId: string };

export interface WorkerApi {
  getSnapshot(): Promise<Snapshot>;
  sendMessage(taskId: string, text: string, via: 'text' | 'voice'): Promise<Snapshot>;
  uploadEvidence(taskId: string, requirementId: string, source: UploadSource): Promise<Snapshot>;
  removeEvidence(taskId: string, evidenceId: string): Promise<Snapshot>;
  startTask(taskId: string): Promise<Snapshot>;
  submitTask(taskId: string): Promise<Snapshot>;
  markRead(ids: string[]): Promise<Snapshot>;
}

// The prototype uses the mock API only when no live URL is configured.
// Live services are exported separately from httpApi.ts.
const url = import.meta.env.VITE_API_URL as string | undefined;
export const api: WorkerApi = url ? unavailableLegacyLiveApi : mockApi;
