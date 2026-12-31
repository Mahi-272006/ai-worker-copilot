from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, Timestamps
from uuid import UUID, NAMESPACE_URL, uuid5

class Worker(Timestamps, Base):
    __tablename__ = "workers"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    employee_id: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(100))
    region: Mapped[str] = mapped_column(String(100))
    assignments: Mapped[list["TaskAssignment"]] = relationship(back_populates="worker")
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)

class TaskTemplate(Timestamps, Base):
    __tablename__ = "task_templates"
    __table_args__ = (UniqueConstraint("family_id", "version"), CheckConstraint("version > 0"))
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    family_id: Mapped[UUID] = mapped_column(default=uuid4)
    version: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    items: Mapped[list["ChecklistItem"]] = relationship(back_populates="template", order_by="ChecklistItem.position")


class TaskAssignment(Timestamps, Base):
    __tablename__ = "task_assignments"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    worker_id: Mapped[UUID] = mapped_column(ForeignKey("workers.id"), index=True)
    template_id: Mapped[UUID] = mapped_column(ForeignKey("task_templates.id"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    location: Mapped[str] = mapped_column(String(200))
    priority: Mapped[str] = mapped_column(String(10))
    __table_args__ = (CheckConstraint("priority IN ('High','Medium','Low')"),)
    worker: Mapped["Worker"] = relationship(back_populates="assignments")
    template: Mapped["TaskTemplate"] = relationship()
    instances: Mapped[list["TaskInstance"]] = relationship(back_populates="assignment")


class TaskInstance(Timestamps, Base):
    __tablename__ = "task_instances"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    assignment_id: Mapped[UUID] = mapped_column(ForeignKey("task_assignments.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint("status IN ('pending','in_progress','submitted','completed')"),)
    assignment: Mapped["TaskAssignment"] = relationship(back_populates="instances")
    progress: Mapped[list["TaskChecklistProgress"]] = relationship(back_populates="instance")


class ChecklistItem(Timestamps, Base):
    __tablename__ = "checklist_items"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    template_id: Mapped[UUID] = mapped_column(ForeignKey("task_templates.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    instructions: Mapped[str] = mapped_column(Text, default="")
    requires_evidence: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    __table_args__ = (UniqueConstraint("template_id", "position"), CheckConstraint("position >= 0"))
    template: Mapped["TaskTemplate"] = relationship(back_populates="items")


class TaskChecklistProgress(Timestamps, Base):
    __tablename__ = "task_checklist_progress"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    instance_id: Mapped[UUID] = mapped_column(ForeignKey("task_instances.id"), index=True)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("checklist_items.id"))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("instance_id", "item_id"), CheckConstraint("status IN ('pending','attention','complete')"))
    instance: Mapped["TaskInstance"] = relationship(back_populates="progress")
    item: Mapped["ChecklistItem"] = relationship()


class Notification(Timestamps, Base):
    __tablename__ = "notifications"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    worker_id: Mapped[UUID] = mapped_column(ForeignKey("workers.id"), index=True)
    task_id: Mapped[UUID | None] = mapped_column(ForeignKey("task_instances.id"))
    type: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (CheckConstraint("type IN ('assignment','deadline','feedback','evidence','approval','rejection','completion')"), Index("ix_notifications_worker_read", "worker_id", "read"))
