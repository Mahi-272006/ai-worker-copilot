
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    worker_id: UUID
    assignment_id: UUID
    task_instance_id: UUID
    checklist_item_id: UUID | None
    replaces_evidence_id: UUID | None = None
    replacement_activated_at: datetime | None = None
    superseded_at: datetime | None = None
    lifecycle_status: Literal["current", "replacement_pending", "superseded"] = "current"

    evidence_type: Literal["audio", "image", "document"]
    original_filename: str
    mime_type: str
    file_size: int

    processing_status: Literal[
        "pending",
        "processing",
        "processed",
        "failed",
    ]

    extracted_information: dict[str, Any] | None
    confidence: float | None
    quality_flags: dict[str, Any] | None


class EvidenceUploadResponse(BaseModel):
    status: Literal["uploaded"]
    evidence_id: UUID
    evidence_type: Literal["audio", "image", "document"]
    original_filename: str
    processing_status: str
    file_size: int


class EvidenceProcessingResponse(BaseModel):
    evidence_id: UUID
    evidence_type: Literal["audio", "image", "document"]
    processing_status: str
    result: dict[str, Any]


class EvidenceProcessingEligibility(BaseModel):
    action: Literal["process", "retry", "recover"] | None
    reason: str | None


class EvidenceListResponse(BaseModel):
    evidence: list[EvidenceOut]

class EvidenceValidationResponse(BaseModel):
    validation_id: UUID
    evidence_id: UUID

    validation_status: Literal[
        "pending",
        "accepted",
        "needs_clarification",
        "needs_more_evidence",
        "rejected",
        "requires_supervisor_review",
    ]

    checks_passed: list[dict | str]
    issues: list[dict]

    requires_worker_confirmation: bool
    requires_supervisor_review: bool



class EvidenceValidationResponse(BaseModel):
    validation_id: UUID
    evidence_id: UUID

    validation_status: Literal[
        "pending",
        "accepted",
        "needs_clarification",
        "needs_more_evidence",
        "rejected",
        "requires_supervisor_review",
    ]

    checks_passed: list[str]
    issues: list[dict[str, Any]]

    completeness_result: dict[str, Any] | None = None

    requires_worker_confirmation: bool
    requires_supervisor_review: bool
