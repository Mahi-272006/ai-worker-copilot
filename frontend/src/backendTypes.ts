/** Contracts for the FastAPI endpoints. UUIDs are supplied by the caller. */
export type UUID = string;
export type TaskStatus = 'pending' | 'in_progress' | 'submitted' | 'completed';
export type ChecklistStatus = 'pending' | 'attention' | 'complete';
export type EvidenceType = 'audio' | 'image' | 'document';
export type ProcessingStatus = 'pending' | 'processing' | 'processed' | 'failed';
export type EvidenceLifecycle = 'current' | 'replacement_pending' | 'superseded';
export type ValidationStatus =
  | 'pending' | 'accepted' | 'needs_clarification' | 'needs_more_evidence'
  | 'rejected' | 'requires_supervisor_review';

export interface WorkerAction {
  worker_id: UUID;
}
export interface ProgressUpdate extends WorkerAction {
  status: 'attention' | 'complete';
}
export type TaskSubmissionRequest = WorkerAction;
export interface ClarificationRequest extends WorkerAction {
  message: string;
  confirmed_validation_id?: UUID | null;
  requested_validation_id?: UUID | null;
}
export interface ClarificationOut {
  id: UUID;
  evidence_id: UUID;
  worker_id: UUID;
  message: string;
  confirmed_validation_id: UUID | null;
  requested_validation_id: UUID | null;
  created_at: string;
}
export interface WorkflowIssue {
  code: string;
  message: string;
  item_id: UUID | null;
  evidence_id: UUID | null;
  requires_supervisor_review: boolean;
}
export interface ChecklistReport {
  item_id: UUID;
  position: number;
  title: string;
  instructions: string;
  requires_evidence: boolean;
  status: ChecklistStatus;
  completed_at: string | null;
}
export interface EvidenceReport {
  evidence_id: UUID;
  checklist_item_id: UUID | null;
  replaces_evidence_id: UUID | null;
  lifecycle_status: EvidenceLifecycle;
  is_active: boolean;
  evidence_type: EvidenceType;
  processing_status: ProcessingStatus;
  validation_status: ValidationStatus;
  latest_validation_id: UUID | null;
  requires_worker_confirmation: boolean;
  requires_supervisor_review: boolean;
  issues: Record<string, unknown>[];
  clarifications: ClarificationOut[];
}
/** Also returned by the checklist, progress and submit endpoints. */
export interface TaskReport {
  worker_id: UUID;
  assignment_id: UUID;
  instance_id: UUID;
  title: string;
  description: string;
  status: TaskStatus;
  submitted_at: string | null;
  completed_at: string | null;
  total_items: number;
  completed_items: number;
  pending_items: number;
  attention_items: number;
  next_item_id: UUID | null;
  checklist: ChecklistReport[];
  evidence: EvidenceReport[];
  blockers: WorkflowIssue[];
  requires_supervisor_review: boolean;
  can_submit: boolean;
}
export type TaskSubmissionResponse = TaskReport;
export interface WorkerTaskSummary {
  worker_id: UUID;
  tasks: TaskReport[];
  missing_instance_assignment_ids: UUID[];
}
export interface EvidenceOut {
  id: UUID;
  worker_id: UUID;
  assignment_id: UUID;
  task_instance_id: UUID;
  checklist_item_id: UUID | null;
  replaces_evidence_id: UUID | null;
  replacement_activated_at: string | null;
  superseded_at: string | null;
  lifecycle_status: EvidenceLifecycle;
  evidence_type: EvidenceType;
  original_filename: string;
  mime_type: string;
  file_size: number;
  processing_status: ProcessingStatus;
  extracted_information: Record<string, unknown> | null;
  confidence: number | null;
  quality_flags: Record<string, unknown> | null;
}
export interface EvidenceUploadRequest extends WorkerAction {
  assignment_id: UUID;
  task_instance_id: UUID;
  checklist_item_id: UUID;
  replaces_evidence_id?: UUID | null;
  evidence_type: EvidenceType;
  file: File;
}
export interface EvidenceUploadResponse {
  status: 'uploaded';
  evidence_id: UUID;
  evidence_type: EvidenceType;
  original_filename: string;
  processing_status: string;
  file_size: number;
}
export interface EvidenceProcessingResponse {
  evidence_id: UUID;
  evidence_type: EvidenceType;
  processing_status: string;
  result: Record<string, unknown>;
}
export type EvidenceProcessingAction = 'process' | 'retry' | 'recover';
export interface EvidenceProcessingEligibility {
  action: EvidenceProcessingAction | null;
  reason: string | null;
}
export interface EvidenceValidationResponse {
  validation_id: UUID;
  evidence_id: UUID;
  validation_status: ValidationStatus;
  checks_passed: string[];
  issues: Record<string, unknown>[];
  completeness_result: Record<string, unknown> | null;
  requires_worker_confirmation: boolean;
  requires_supervisor_review: boolean;
}
export interface EvidenceListResponse {
  evidence: EvidenceOut[];
}
export type SupervisorIntent = 'task' | 'guidance' | 'evidence' | 'report' | 'unknown';
export type Specialist = 'task_understanding' | 'worker_guidance' | 'multimodal_evidence' | 'validation';
export interface SupervisorChatRequest extends WorkerAction {
  assignment_id?: UUID | null;
  evidence_id?: UUID | null;
  user_message: string;
}
export interface SupervisorChatResponse {
  final_response: string;
  agents_used: Specialist[];
  intent: SupervisorIntent;
  requires_clarification: boolean;
  requires_supervisor_review: boolean;
  validation_status: string | null;
  agent_results: Record<string, Record<string, unknown>>;
}
export interface HealthResponse {
  status: string;
}
/** FastAPI detail can be a string, validation array, or workflow blocker object. */
export interface ApiErrorResponse {
  detail?: unknown;
}
