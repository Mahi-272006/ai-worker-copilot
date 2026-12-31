
import logging
from uuid import UUID

from fastapi import UploadFile, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.work import TaskAssignment, Worker, ChecklistItem
from app.models.evidence import Evidence
from app.repositories.assignments import AssignmentRepository
from app.services.active_evidence import select_active_evidence

from app.repositories.evidence import (
    create_evidence,
    get_evidence_by_id,
    get_task_evidence,
    update_evidence,
)

from app.services.evidence_storage import (
    save_evidence_file,
    delete_evidence_file,
)

logger = logging.getLogger(__name__)


def prepare_evidence_reprocessing(db: Session, evidence) -> None:
    """Do not overwrite extracted information that still requires human review."""
    if evidence.superseded_at is not None:
        raise HTTPException(409, "Superseded evidence cannot be reprocessed.")
    from app.models.evidence_validation import EvidenceClarification, EvidenceValidation
    from app.services.supervisor_safety import needs_human_review

    prior_review = (
        db.query(EvidenceValidation)
        .filter(EvidenceValidation.evidence_id == evidence.id,
                (EvidenceValidation.requires_supervisor_review == True)
                | (EvidenceValidation.validation_status == "requires_supervisor_review"))
        .first()
    )
    if prior_review or needs_human_review(evidence.extracted_information):
        raise HTTPException(409, "Evidence with unresolved human review cannot be reprocessed.")
    if db.query(EvidenceValidation).filter(EvidenceValidation.evidence_id == evidence.id).first():
        raise HTTPException(409, "Validated evidence cannot be overwritten. Upload replacement evidence.")
    if db.query(EvidenceClarification).filter(EvidenceClarification.evidence_id == evidence.id).first():
        raise HTTPException(409, "Evidence with clarification history cannot be reprocessed.")


def lock_evidence_task(db: Session, evidence):
    """Hold the current task lock while evidence state is checked or changed."""
    instance = AssignmentRepository(db).lock_current_instance(evidence.worker_id, evidence.assignment_id)
    if instance is None or instance.id != evidence.task_instance_id:
        raise HTTPException(409, "Evidence does not belong to the current task instance.")
    if instance.status not in {"pending", "in_progress"}:
        raise HTTPException(409, "This task is already submitted or completed.")
    db.refresh(evidence)
    return instance


def upload_evidence(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
    task_instance_id: UUID,
    file: UploadFile,
    evidence_type: str,
    checklist_item_id: UUID | None = None,
    replaces_evidence_id: UUID | None = None,
) -> dict:
    try:
        return _upload_evidence(db, worker_id, assignment_id, task_instance_id, file,
                                evidence_type, checklist_item_id, replaces_evidence_id)
    except Exception:
        db.rollback()
        raise


def _upload_evidence(
    db: Session, worker_id: UUID, assignment_id: UUID, task_instance_id: UUID,
    file: UploadFile, evidence_type: str, checklist_item_id: UUID | None,
    replaces_evidence_id: UUID | None = None,
) -> dict:
    """
    Save an uploaded file and create its Evidence database record.
    """

    # 1. Verify that the worker exists.
    worker = (
        db.query(Worker)
        .filter(Worker.id == worker_id)
        .first()
    )

    if not worker:
        raise HTTPException(
            status_code=404,
            detail="Worker not found.",
        )

    # 2. Verify that the assignment belongs to this worker.
    assignment = (
        db.query(TaskAssignment)
        .filter(
            TaskAssignment.id == assignment_id,
            TaskAssignment.worker_id == worker_id,
        )
        .first()
    )

    if not assignment:
        raise HTTPException(
            status_code=404,
            detail="Task assignment not found.",
        )

    # 3. Verify that the task instance belongs to the assignment.
    instance = AssignmentRepository(db).lock_current_instance(worker_id, assignment_id)

    if not instance or instance.id != task_instance_id:
        raise HTTPException(
            status_code=404,
            detail="Task instance not found.",
        )

    # 4. Do not accept evidence for closed tasks.
    if instance.status in ("submitted", "completed"):
        raise HTTPException(
            status_code=409,
            detail="Cannot upload evidence for a closed task.",
        )

    # 5. Every new upload is checklist evidence. The current instance was
    # resolved through this assignment, so its template defines the valid items.
    if checklist_item_id is None:
        raise HTTPException(400, "Select a checklist item before uploading evidence.")
    checklist_item = (
        db.query(ChecklistItem)
        .filter(
            ChecklistItem.id == checklist_item_id,
            ChecklistItem.template_id == assignment.template_id,
        )
        .first()
    )
    if not checklist_item:
        raise HTTPException(404, "Checklist item does not belong to this task. Select an item from this task.")

    existing = (db.query(Evidence).filter(
        Evidence.worker_id == worker_id, Evidence.assignment_id == assignment_id,
        Evidence.task_instance_id == task_instance_id, Evidence.checklist_item_id == checklist_item_id,
    ).all())
    active = select_active_evidence(db, existing).get(checklist_item_id)
    if replaces_evidence_id is None and active is not None:
        raise HTTPException(409, "This checklist item already has evidence. Use Upload replacement.")
    if replaces_evidence_id is not None:
        original = db.get(Evidence, replaces_evidence_id)
        if (original is None or original.worker_id != worker_id or original.assignment_id != assignment_id
                or original.task_instance_id != task_instance_id or original.checklist_item_id != checklist_item_id):
            raise HTTPException(404, "Original evidence does not belong to this checklist item and task.")
        if original.lifecycle_status != "current" or active is None or active.id != original.id:
            raise HTTPException(409, "Only active evidence can be replaced.")

    # 6. Save the original file.
    try:
        file_data = save_evidence_file(file=file, evidence_type=evidence_type)
    except OSError:
        db.rollback()
        logger.exception("Evidence storage failed")
        raise HTTPException(503, "Evidence storage is temporarily unavailable.") from None

    commit_started = False
    try:
        if instance.status == "pending":
            instance.status = "in_progress"
        # 7. Create the database record.
        evidence_data = {
            "worker_id": worker_id,
            "assignment_id": assignment_id,
            "task_instance_id": task_instance_id,
            "checklist_item_id": checklist_item_id,
            "replaces_evidence_id": replaces_evidence_id,
            "evidence_type": evidence_type,
            "original_filename": file_data["original_filename"],
            "storage_path": file_data["storage_path"],
            "mime_type": file_data["mime_type"],
            "file_size": file_data["file_size"],
            "processing_status": "pending",
        }

        evidence = create_evidence(
            db=db,
            evidence_data=evidence_data,
        )

        result = {
            "status": "uploaded",
            "evidence_id": str(evidence.id),
            "evidence_type": evidence.evidence_type,
            "original_filename": evidence.original_filename,
            "processing_status": evidence.processing_status,
            "file_size": evidence.file_size,
        }
        commit_started = True
        db.commit()

    except Exception as exc:
        db.rollback()
        # A lost commit acknowledgement can leave the row committed. Preserve
        # the file in that case rather than deleting potentially referenced data.
        if not commit_started or isinstance(exc, IntegrityError):
            delete_evidence_file(file_data["storage_path"])
        else:
            logger.warning("Evidence commit outcome unknown; file retained for reconciliation")
        raise

    return result


def retrieve_evidence(
    db: Session,
    evidence_id: UUID,
    worker_id: UUID,
):
    """
    Retrieve evidence belonging to a particular worker.
    """

    evidence = get_evidence_by_id(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found.",
        )

    return evidence


def retrieve_task_evidence(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
):
    """
    Retrieve all evidence belonging to a worker's task.
    """

    assignment = (
        db.query(TaskAssignment)
        .filter(
            TaskAssignment.id == assignment_id,
            TaskAssignment.worker_id == worker_id,
        )
        .first()
    )

    if not assignment:
        raise HTTPException(
            status_code=404,
            detail="Task assignment not found.",
        )

    return get_task_evidence(
        db=db,
        worker_id=worker_id,
        assignment_id=assignment_id,
    )
