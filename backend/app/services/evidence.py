
from uuid import UUID

from fastapi import UploadFile, HTTPException
from sqlalchemy.orm import Session

from app.models.work import TaskAssignment, TaskInstance, Worker, ChecklistItem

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


def upload_evidence(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
    task_instance_id: UUID,
    file: UploadFile,
    evidence_type: str,
    checklist_item_id: UUID | None = None,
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
    instance = (
        db.query(TaskInstance)
        .filter(
            TaskInstance.id == task_instance_id,
            TaskInstance.assignment_id == assignment_id,
        )
        .first()
    )

    if not instance:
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

    # 5. If a checklist item is provided, verify its template.
    if checklist_item_id is not None:
        checklist_item = (
            db.query(ChecklistItem)
            .filter(
                ChecklistItem.id == checklist_item_id,
                ChecklistItem.template_id == assignment.template_id,
            )
            .first()
        )

        if not checklist_item:
            raise HTTPException(
                status_code=404,
                detail="Checklist item does not belong to this task.",
            )

    # 6. Save the original file.
    file_data = save_evidence_file(
        file=file,
        evidence_type=evidence_type,
    )

    try:
        # 7. Create the database record.
        evidence_data = {
            "worker_id": worker_id,
            "assignment_id": assignment_id,
            "task_instance_id": task_instance_id,
            "checklist_item_id": checklist_item_id,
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

        db.commit()
        db.refresh(evidence)

    except Exception:
        db.rollback()
        delete_evidence_file(file_data["storage_path"])
        raise

    return {
        "status": "uploaded",
        "evidence_id": str(evidence.id),
        "evidence_type": evidence.evidence_type,
        "original_filename": evidence.original_filename,
        "processing_status": evidence.processing_status,
        "file_size": evidence.file_size,
    }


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
