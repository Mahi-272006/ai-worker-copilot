import type { Snapshot } from '../types';
import { mockApi } from './mockBackend';
import { httpApi } from './httpApi';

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

// Set VITE_API_URL to point the same UI at FastAPI.
const url = import.meta.env.VITE_API_URL as string | undefined;
export const api: WorkerApi = url ? httpApi(url) : mockApi;
