from datetime import datetime
from uuid import UUID
from typing import Literal
from pydantic import BaseModel, ConfigDict


class FromModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class WorkerOut(FromModel):
    id: UUID
    employee_id: str
    name: str
    role: str
    region: str


class ChecklistItemOut(FromModel):
    id: UUID
    position: int
    title: str
    instructions: str


class ProgressOut(BaseModel):
    item: ChecklistItemOut
    status: Literal["pending", "attention", "complete"]


class TaskOut(BaseModel):
    id: UUID
    template_id: UUID
    template_version: int
    title: str
    description: str
    location: str
    priority: Literal["High", "Medium", "Low"]
    status: Literal["pending", "in_progress", "submitted", "completed"]
    assigned_at: datetime
    due_at: datetime


class NotificationOut(FromModel):
    id: UUID
    task_id: UUID | None
    type: str
    title: str
    body: str
    read: bool
    created_at: datetime
