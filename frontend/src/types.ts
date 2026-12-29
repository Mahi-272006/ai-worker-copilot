// Shared contract between the UI and the backend. Mirror these as Pydantic models in FastAPI.
export type Priority = 'High' | 'Medium' | 'Low';
export type TaskStatus = 'pending' | 'in_progress' | 'submitted' | 'completed';
export type EvidenceStatus = 'verified' | 'needs_review' | 'unclear' | 'processing';
export type StepStatus = 'complete' | 'attention' | 'pending';

export interface Field { label: string; value: string }

/** A scripted extraction result. Only the mock backend uses these. */
export interface Sample {
  id: string;
  label: string;
  fileName: string;
  status: Exclude<EvidenceStatus, 'processing'>;
  confidence: number;
  fields: Field[];
  note?: string;
  conflict?: string;
}

export interface Requirement { id: string; label: string; kind: 'photo' | 'document'; samples: Sample[] }

export interface Step { id: string; title: string; instructions: string[]; requirementId: string }

export interface Evidence {
  id: string;
  requirementId: string;
  fileName: string;
  kind: 'photo' | 'document';
  previewUrl?: string;
  status: EvidenceStatus;
  confidence: number | null;
  fields: Field[];
  note?: string;
  conflict?: string;
  uploadedAt: string;
  isSample: boolean;
}

export interface Message {
  id: string;
  from: 'worker' | 'assistant';
  text: string;
  at: string;
  via?: 'text' | 'voice' | 'file';
  suggestions?: string[];
}

/** Computed by the backend. The UI displays it and never derives completion itself. */
export interface Evaluation {
  steps: Record<string, StepStatus>;
  requirements: Record<string, 'verified' | 'needs_review' | 'unclear' | 'missing' | 'processing'>;
  issues: { id: string; severity: 'error' | 'warning'; title: string; detail: string }[];
  progress: number;
  canSubmit: boolean;
  blockers: string[];
}

export interface Task {
  id: string;
  title: string;
  description: string;
  location: string;
  priority: Priority;
  status: TaskStatus;
  assignedAt: string;
  dueAt: string;
  requirements: Requirement[];
  steps: Step[];
  evidence: Evidence[];
  messages: Message[];
  evaluation: Evaluation;
}

export type ReviewStatus = 'Under review' | 'Approved' | 'Correction requested' | 'Rejected';

export interface Submission {
  id: string;
  taskId: string;
  taskTitle: string;
  submittedAt: string;
  review: ReviewStatus;
  report: 'generating' | 'ready';
  feedback?: string;
  corrections: string[];
  evidence: Evidence[];
  checks: { label: string; result: 'Passed' | 'Failed'; detail: string }[];
}

export type NoticeType = 'assignment' | 'deadline' | 'feedback' | 'evidence' | 'approval' | 'rejection' | 'completion';

export interface Notice { id: string; type: NoticeType; title: string; body: string; at: string; read: boolean; taskId?: string; submissionId?: string }

export interface Worker { name: string; role: string; employeeId: string; region: string }

export interface Snapshot { worker: Worker; tasks: Task[]; submissions: Submission[]; notices: Notice[] }
