from datetime import datetime
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, ConfigDict


class TaskSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    assignment_id: UUID
    instance_id: UUID | None
    template_id: UUID
    template_version: int
    title: str
    description: str
    location: str
    priority: Literal["High", "Medium", "Low"]
    status: str
    assigned_at: datetime
    due_at: datetime


class TaskChecklistDetail(BaseModel):
    id: UUID
    position: int
    title: str
    instructions: str
    status: Literal["pending", "attention", "complete"]


class TaskDetails(BaseModel):
    assignment_id: UUID
    instance_id: UUID | None
    template_id: UUID
    template_version: int
    title: str
    description: str
    location: str
    priority: Literal["High", "Medium", "Low"]
    status: str
    assigned_at: datetime
    due_at: datetime
    checklist: list[TaskChecklistDetail]


class TaskUnderstandingResponse(BaseModel):
    status: Literal[
        "matched",
        "ambiguous",
        "not_found",
        "no_assignments",
        "ineligible",
        "needs_clarification",
    ]

    message: str
    task: TaskDetails | None = None
    candidates: list[TaskSummary] = []