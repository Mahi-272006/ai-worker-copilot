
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


class EvidenceListResponse(BaseModel):
    evidence: list[EvidenceOut]
