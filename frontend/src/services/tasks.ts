import type {
  ClarificationOut, ClarificationRequest, ProgressUpdate, TaskReport,
  TaskSubmissionRequest, TaskSubmissionResponse, UUID, WorkerTaskSummary,
} from '../backendTypes';
import { apiClient } from './client';

const workerQuery = (workerId: UUID) => new URLSearchParams({ worker_id: workerId }).toString();
const taskPath = (assignmentId: UUID) => `/api/tasks/${encodeURIComponent(assignmentId)}`;

export const taskApi = {
  list: (workerId: UUID) =>
    apiClient.get<WorkerTaskSummary>(`/api/workers/${encodeURIComponent(workerId)}/tasks`),
  report: (assignmentId: UUID, workerId: UUID) =>
    apiClient.get<TaskReport>(`${taskPath(assignmentId)}/report?${workerQuery(workerId)}`),
  checklist: (assignmentId: UUID, workerId: UUID) =>
    apiClient.get<TaskReport>(`${taskPath(assignmentId)}/checklist?${workerQuery(workerId)}`),
  updateProgress: (assignmentId: UUID, itemId: UUID, request: ProgressUpdate) =>
    apiClient.postJson<TaskReport>(
      `${taskPath(assignmentId)}/checklist/${encodeURIComponent(itemId)}/progress`, request),
  submit: (assignmentId: UUID, request: TaskSubmissionRequest) =>
    apiClient.postJson<TaskSubmissionResponse>(`${taskPath(assignmentId)}/submit`, request),
  clarify: (assignmentId: UUID, evidenceId: UUID, request: ClarificationRequest) =>
    apiClient.postJson<ClarificationOut>(
      `${taskPath(assignmentId)}/evidence/${encodeURIComponent(evidenceId)}/clarifications`, request),
};
