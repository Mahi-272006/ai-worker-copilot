from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class SupervisorIntent(StrEnum):
    TASK = "task"
    GUIDANCE = "guidance"
    EVIDENCE = "evidence"
    REPORT = "report"
    UNKNOWN = "unknown"


class Specialist(StrEnum):
    TASK = "task_understanding"
    GUIDANCE = "worker_guidance"
    EVIDENCE = "multimodal_evidence"
    VALIDATION = "validation"


class RouteDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: SupervisorIntent
    selected_agent: Specialist | None
    requires_clarification: StrictBool


class SupervisorChatRequest(BaseModel):
    worker_id: UUID
    assignment_id: UUID | None = None
    evidence_id: UUID | None = None
    user_message: str = Field(min_length=1, max_length=4000)


class SupervisorChatResponse(BaseModel):
    final_response: str
    agents_used: list[Specialist]
    intent: SupervisorIntent
    requires_clarification: bool
    requires_supervisor_review: bool
    validation_status: str | None = None
    agent_results: dict[str, dict[str, Any]] = Field(default_factory=dict)
