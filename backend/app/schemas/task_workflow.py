from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

TaskStatus = Literal["pending", "in_progress", "submitted", "completed"]
ProgressStatus = Literal["pending", "attention", "complete"]


class ProgressUpdate(BaseModel):
    worker_id: UUID
    status: Literal["attention", "complete"]


class WorkerAction(BaseModel):
    worker_id: UUID


class ClarificationRequest(WorkerAction):
    message: str = Field(min_length=1, max_length=4000)
    confirmed_validation_id: UUID | None = None
    requested_validation_id: UUID | None = None

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Clarification cannot be blank.")
        return value.strip()


class ClarificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    evidence_id: UUID
    worker_id: UUID
    message: str
    confirmed_validation_id: UUID | None = None
    requested_validation_id: UUID | None = None
    created_at: datetime


class WorkflowIssue(BaseModel):
    code: str
    message: str
    item_id: UUID | None = None
    evidence_id: UUID | None = None
    requires_supervisor_review: bool = False


class EvidenceReport(BaseModel):
    evidence_id: UUID
    checklist_item_id: UUID | None
    replaces_evidence_id: UUID | None = None
    lifecycle_status: Literal["current", "replacement_pending", "superseded"] = "current"
    is_active: bool = False
    evidence_type: str
    processing_status: str
    validation_status: str
    latest_validation_id: UUID | None = None
    requires_worker_confirmation: bool
    requires_supervisor_review: bool
    issues: list[dict[str, Any]]
    clarifications: list[ClarificationOut] = Field(default_factory=list)


class ChecklistReport(BaseModel):
    item_id: UUID
    position: int
    title: str
    instructions: str
    requires_evidence: bool
    status: ProgressStatus
    completed_at: datetime | None


class TaskReport(BaseModel):
    worker_id: UUID
    assignment_id: UUID
    instance_id: UUID
    title: str
    description: str
    status: TaskStatus
    submitted_at: datetime | None
    completed_at: datetime | None
    total_items: int
    completed_items: int
    pending_items: int
    attention_items: int
    next_item_id: UUID | None
    checklist: list[ChecklistReport]
    evidence: list[EvidenceReport]
    blockers: list[WorkflowIssue]
    requires_supervisor_review: bool
    can_submit: bool


class WorkerTaskSummary(BaseModel):
    worker_id: UUID
    tasks: list[TaskReport]
    missing_instance_assignment_ids: list[UUID] = Field(default_factory=list)
