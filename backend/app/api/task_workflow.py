from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.task_workflow import (
    ClarificationOut, ClarificationRequest, ProgressUpdate, TaskReport, WorkerAction, WorkerTaskSummary,
)
from app.services import task_workflow

router = APIRouter(tags=["Task workflow"])


@router.get("/workers/{worker_id}/tasks", response_model=WorkerTaskSummary)
def worker_tasks(worker_id: UUID, db: Session = Depends(get_db)):
    return task_workflow.worker_summary(db, worker_id)


@router.get("/tasks/{assignment_id}/report", response_model=TaskReport)
def report(assignment_id: UUID, worker_id: UUID, db: Session = Depends(get_db)):
    return task_workflow.task_report(db, worker_id, assignment_id)


@router.get("/tasks/{assignment_id}/checklist", response_model=TaskReport)
def checklist(assignment_id: UUID, worker_id: UUID, db: Session = Depends(get_db)):
    return task_workflow.task_report(db, worker_id, assignment_id)


@router.post("/tasks/{assignment_id}/checklist/{item_id}/progress", response_model=TaskReport)
def progress(assignment_id: UUID, item_id: UUID, request: ProgressUpdate, db: Session = Depends(get_db)):
    return task_workflow.update_progress(db, request.worker_id, assignment_id, item_id, request.status)


@router.post("/tasks/{assignment_id}/submit", response_model=TaskReport)
def submit(assignment_id: UUID, request: WorkerAction, db: Session = Depends(get_db)):
    return task_workflow.submit_task(db, request.worker_id, assignment_id)


@router.post("/tasks/{assignment_id}/evidence/{evidence_id}/clarifications", response_model=ClarificationOut)
def clarify(assignment_id: UUID, evidence_id: UUID, request: ClarificationRequest, db: Session = Depends(get_db)):
    return task_workflow.record_clarification(
        db, request.worker_id, assignment_id, evidence_id, request.message, request.confirmed_validation_id,
        request.requested_validation_id
    )
