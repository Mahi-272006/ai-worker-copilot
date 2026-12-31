import type {
  EvidenceListResponse, EvidenceOut, EvidenceProcessingResponse, EvidenceProcessingEligibility, EvidenceUploadRequest,
  EvidenceUploadResponse, EvidenceValidationResponse, UUID,
} from '../backendTypes';
import { apiClient } from './client';

const evidencePath = (id: UUID) => `/api/evidence/${encodeURIComponent(id)}`;
const workerQuery = (workerId: UUID) => new URLSearchParams({ worker_id: workerId }).toString();
const workerForm = (workerId: UUID) => {
  const form = new FormData();
  form.append('worker_id', workerId);
  return form;
};

export const evidenceApi = {
  upload: (request: EvidenceUploadRequest) => {
    const form = workerForm(request.worker_id);
    form.append('assignment_id', request.assignment_id);
    form.append('task_instance_id', request.task_instance_id);
    form.append('evidence_type', request.evidence_type);
    form.append('checklist_item_id', request.checklist_item_id);
    if (request.replaces_evidence_id) form.append('replaces_evidence_id', request.replaces_evidence_id);
    form.append('file', request.file);
    return apiClient.postForm<EvidenceUploadResponse>('/api/evidence/upload', form);
  },
  process: (evidenceId: UUID, workerId: UUID, recoverAbandoned = false) => {
    const form = workerForm(workerId);
    if (recoverAbandoned) form.append('recover_abandoned', 'true');
    return apiClient.postForm<EvidenceProcessingResponse>(`${evidencePath(evidenceId)}/process`, form);
  },
  processingEligibility: (evidenceId: UUID, workerId: UUID) =>
    apiClient.get<EvidenceProcessingEligibility>(
      `${evidencePath(evidenceId)}/processing-eligibility?${workerQuery(workerId)}`),
  validate: (evidenceId: UUID, workerId: UUID) =>
    apiClient.postForm<EvidenceValidationResponse>(`${evidencePath(evidenceId)}/validate`, workerForm(workerId)),
  get: (evidenceId: UUID, workerId: UUID) =>
    apiClient.get<EvidenceOut>(`${evidencePath(evidenceId)}?${workerQuery(workerId)}`),
  listForTask: (assignmentId: UUID, workerId: UUID) =>
    apiClient.get<EvidenceListResponse>(
      `/api/evidence/task/${encodeURIComponent(assignmentId)}?${workerQuery(workerId)}`),
};
