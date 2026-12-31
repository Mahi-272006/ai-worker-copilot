from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models import (
    TaskAssignment, TaskInstance, TaskChecklistProgress, Evidence, EvidenceValidation, EvidenceClarification,
)
from app.repositories.assignments import AssignmentRepository
from app.repositories.evidence import get_task_evidence
from app.repositories.workers import WorkerRepository
from app.schemas.task_workflow import (
    ChecklistReport, ClarificationOut, EvidenceReport, TaskReport, WorkerTaskSummary, WorkflowIssue,
)
from app.services.supervisor_safety import needs_human_review
from app.services.evidence_confirmation import validation_resolves_confirmation
from app.services.active_evidence import select_active_evidence
from app.tools.assess_evidence_confidence import extraction_fingerprint


def current_instance(assignment: TaskAssignment) -> TaskInstance:
    if not assignment.instances:
        raise HTTPException(409, "This assignment has no task instance.")
    return max(assignment.instances, key=lambda i: (i.created_at, str(i.id)))


def get_assignment(db: Session, worker_id: UUID, assignment_id: UUID) -> TaskAssignment:
    assignment = AssignmentRepository(db).get_worker_assignment(worker_id, assignment_id)
    if assignment is None:
        raise HTTPException(404, "Task assignment not found.")
    return assignment


def build_task_report(
    db: Session, assignment: TaskAssignment, instance: TaskInstance,
    assignment_evidence: list[Evidence] | None = None,
) -> TaskReport:
    items = sorted(assignment.template.items, key=lambda i: i.position)
    progress = {p.item_id: p for p in instance.progress}
    checklist = [
        ChecklistReport(
            item_id=i.id, position=i.position, title=i.title, instructions=i.instructions,
            requires_evidence=i.requires_evidence,
            status=progress[i.id].status if i.id in progress else "pending",
            completed_at=progress[i.id].completed_at if i.id in progress else None,
        ) for i in items
    ]
    if assignment_evidence is None:
        assignment_evidence = get_task_evidence(db, assignment.worker_id, assignment.id)
    records = [e for e in assignment_evidence if e.task_instance_id == instance.id]
    records.sort(key=lambda e: (e.created_at, str(e.id)), reverse=True)
    validations = []
    clarifications = {}
    if assignment_evidence:
        validations = (
            db.query(EvidenceValidation)
            .filter(EvidenceValidation.evidence_id.in_([e.id for e in assignment_evidence]))
            .order_by(EvidenceValidation.created_at.desc(), EvidenceValidation.id.desc())
            .all()
        )
        responses = (
            db.query(EvidenceClarification)
            .filter(EvidenceClarification.evidence_id.in_([e.id for e in records]))
            .order_by(EvidenceClarification.created_at, EvidenceClarification.id)
            .all()
        )
        for response in responses:
            clarifications.setdefault(response.evidence_id, []).append(ClarificationOut.model_validate(response))
    latest_validation = {}
    review_ids = set()
    confirmation_ids = set()
    for v in validations:
        latest_validation.setdefault(v.evidence_id, v)
        if v.requires_worker_confirmation or v.validation_status == "needs_clarification":
            confirmation_ids.add(v.evidence_id)
        if v.requires_supervisor_review or v.validation_status == "requires_supervisor_review":
            review_ids.add(v.evidence_id)
    evidence = []
    blockers = []

    def issue(code, message, item_id=None, evidence_id=None, review=False):
        blockers.append(WorkflowIssue(code=code, message=message, item_id=item_id,
                                      evidence_id=evidence_id, requires_supervisor_review=review))

    for e in assignment_evidence:
        if e.task_instance_id != instance.id and (
            e.id in review_ids or needs_human_review(e.extracted_information)
        ):
            issue("supervisor_review", "Earlier task evidence requires unresolved human review.",
                  e.checklist_item_id, e.id, True)

    active_by_item = select_active_evidence(db, records, validations)
    latest_by_item = {}
    item_ids = {i.id for i in items}
    for e in records:
        v = latest_validation.get(e.id)
        review = e.id in review_ids or needs_human_review(e.extracted_information)
        confirmed = validation_resolves_confirmation(db, e, v)
        evidence.append(EvidenceReport(
            evidence_id=e.id, checklist_item_id=e.checklist_item_id, evidence_type=e.evidence_type,
            replaces_evidence_id=e.replaces_evidence_id, lifecycle_status=e.lifecycle_status,
            is_active=bool(e.checklist_item_id in active_by_item and active_by_item[e.checklist_item_id].id == e.id),
            processing_status=e.processing_status, validation_status=v.validation_status if v else "pending",
            latest_validation_id=v.id if v else None,
            requires_worker_confirmation=e.id in confirmation_ids and not confirmed,
            requires_supervisor_review=review, issues=v.issues if v else [],
            clarifications=clarifications.get(e.id, []),
        ))
        if review:
            issue("supervisor_review", "Evidence requires unresolved human review.",
                  e.checklist_item_id, e.id, True)
        # Preserve review flags for every historical record, but only current
        # evidence participates in ordinary checklist acceptance.
        if e.lifecycle_status != "current":
            continue
        if e.processing_status == "processing" and (
            e.checklist_item_id in active_by_item and active_by_item[e.checklist_item_id].id == e.id
        ):
            issue("evidence_processing", "Evidence processing is still in progress.",
                  e.checklist_item_id, e.id)
        if e.checklist_item_id not in item_ids:
            issue("unlinked_evidence", "Evidence must be linked to a checklist item.", evidence_id=e.id)
        elif active_by_item[e.checklist_item_id].id == e.id:
            latest_by_item.setdefault(e.checklist_item_id, evidence[-1])

    if not checklist:
        issue("empty_checklist", "The task has no configured checklist.", review=True)
    for item in checklist:
        if item.status != "complete":
            issue("item_incomplete", f"Complete checklist item: {item.title}.", item.item_id)
        e = latest_by_item.get(item.item_id)
        if e is None:
            if item.requires_evidence:
                issue("evidence_missing", "Required evidence has not been submitted.", item.item_id)
        elif e.processing_status != "processed":
            issue("evidence_processing", "Evidence has not been processed successfully.", item.item_id, e.evidence_id)
        elif e.validation_status != "accepted" or e.requires_worker_confirmation:
            issue("validation_unresolved", "Evidence validation or worker confirmation is unresolved.",
                  item.item_id, e.evidence_id)
    if instance.status == "submitted":
        issue("task_review_pending", "Submitted task is awaiting supervisor review.", review=True)
    return TaskReport(
        worker_id=assignment.worker_id, assignment_id=assignment.id, instance_id=instance.id,
        title=assignment.template.title, description=assignment.template.description, status=instance.status,
        submitted_at=instance.submitted_at, completed_at=instance.completed_at,
        total_items=len(checklist), completed_items=sum(i.status == "complete" for i in checklist),
        pending_items=sum(i.status == "pending" for i in checklist),
        attention_items=sum(i.status == "attention" for i in checklist),
        next_item_id=next((i.item_id for i in checklist if i.status != "complete"), None),
        checklist=checklist, evidence=evidence, blockers=blockers,
        requires_supervisor_review=any(b.requires_supervisor_review for b in blockers),
        can_submit=instance.status in {"pending", "in_progress"} and not blockers,
    )


def task_report(db: Session, worker_id: UUID, assignment_id: UUID) -> TaskReport:
    # Writers lock this same row before changing task-related records.
    instance = AssignmentRepository(db).lock_current_instance(worker_id, assignment_id, read=True)
    assignment = get_assignment(db, worker_id, assignment_id)
    return build_task_report(db, assignment, instance or current_instance(assignment))

def worker_summary(db: Session, worker_id: UUID) -> WorkerTaskSummary:
    from sqlalchemy import text

    diagnostic = db.execute(text("""
        SELECT
            current_database(),
            current_user,
            current_schema(),
            current_setting('search_path')
    """)).one()

    print("API DATABASE DIAGNOSTIC:", diagnostic)
    print("REQUESTED WORKER ID:", worker_id)

    worker = WorkerRepository(db).get_by_id(worker_id)
    print("WORKER FOUND:", worker is not None)

    if worker is None:
        raise HTTPException(404, "Worker not found.")
    if WorkerRepository(db).get_by_id(worker_id) is None:
        raise HTTPException(404, "Worker not found.")
    assignments = AssignmentRepository(db).get_worker_assignments(worker_id)
    if not assignments:
        return WorkerTaskSummary(worker_id=worker_id, tasks=[], missing_instance_assignment_ids=[])
    current_ids = {a.id: current_instance(a).id for a in assignments if a.instances}
    repo = AssignmentRepository(db)
    repo.lock_report_instances(list(current_ids.values()))
    refreshed = {a.id: a for a in repo.get_assignments_for_report(worker_id, list(current_ids))}
    evidence_by_assignment = {}
    for evidence in db.scalars(
        select(Evidence).where(Evidence.worker_id == worker_id,
                               Evidence.assignment_id.in_(list(current_ids)))
        .order_by(Evidence.created_at.desc())
    ):
        evidence_by_assignment.setdefault(evidence.assignment_id, []).append(evidence)
    tasks, missing = [], []
    for original in assignments:
        if original.id not in current_ids:
            missing.append(original.id)
            continue
        assignment = refreshed[original.id]
        instance = next(i for i in assignment.instances if i.id == current_ids[original.id])
        tasks.append(build_task_report(db, assignment, instance, evidence_by_assignment.get(original.id, [])))
    return WorkerTaskSummary(worker_id=worker_id, tasks=tasks, missing_instance_assignment_ids=missing)


def lock_open_instance(db: Session, worker_id: UUID, assignment_id: UUID):
    repo = AssignmentRepository(db)
    instance = repo.lock_current_instance(worker_id, assignment_id)
    if instance is None:
        get_assignment(db, worker_id, assignment_id)
        raise HTTPException(409, "This assignment has no task instance.")
    if instance.status not in {"pending", "in_progress"}:
        raise HTTPException(409, "This task is already submitted or completed.")
    return instance


def update_progress(db: Session, worker_id: UUID, assignment_id: UUID, item_id: UUID, status: str) -> TaskReport:
    try:
        instance = lock_open_instance(db, worker_id, assignment_id)
        assignment = instance.assignment
        report = build_task_report(db, assignment, instance)
        item = next((i for i in report.checklist if i.item_id == item_id), None)
        if item is None:
            raise HTTPException(404, "Checklist item not found for this task.")
        if status not in {"attention", "complete"} or item.status == "complete" or item.status == status:
            raise HTTPException(409, "Invalid checklist progress transition.")
        if report.next_item_id != item_id:
            raise HTTPException(409, "Complete earlier checklist items first.")
        if status == "complete":
            blockers = [b for b in report.blockers if b.code != "item_incomplete" and (
                b.item_id == item_id or b.requires_supervisor_review or b.code == "unlinked_evidence"
            )]
            if blockers:
                raise HTTPException(409, {"message": "Checklist requirements are unresolved.",
                                          "blockers": [b.model_dump(mode="json") for b in blockers]})
        progress = next((p for p in instance.progress if p.item_id == item_id), None)
        if progress is None:
            progress = TaskChecklistProgress(instance_id=instance.id, item_id=item_id)
            db.add(progress)
        progress.status = status
        if status == "complete":
            progress.completed_at = datetime.now(timezone.utc)
        if instance.status == "pending":
            instance.status = "in_progress"
        db.flush()
        db.expire(instance, ["progress"])
        result = build_task_report(db, assignment, instance)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def submit_task(db: Session, worker_id: UUID, assignment_id: UUID) -> TaskReport:
    try:
        instance = lock_open_instance(db, worker_id, assignment_id)
        assignment = instance.assignment
        report = build_task_report(db, assignment, instance)
        if not report.can_submit:
            raise HTTPException(409, {"message": "Task submission is blocked.",
                                      "blockers": [b.model_dump(mode="json") for b in report.blockers]})
        instance.status = "submitted"
        instance.submitted_at = datetime.now(timezone.utc)
        db.flush()
        result = build_task_report(db, assignment, instance)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def record_clarification(
    db: Session, worker_id: UUID, assignment_id: UUID, evidence_id: UUID, message: str,
    confirmed_validation_id: UUID | None = None,
    requested_validation_id: UUID | None = None,
) -> ClarificationOut:
    from app.models import Evidence

    try:
        instance = lock_open_instance(db, worker_id, assignment_id)
        evidence = (
            db.query(Evidence)
            .filter(Evidence.id == evidence_id, Evidence.worker_id == worker_id,
                    Evidence.assignment_id == assignment_id, Evidence.task_instance_id == instance.id)
            .first()
        )
        if evidence is None:
            raise HTTPException(404, "Evidence not found for this task.")
        from app.services.active_evidence import select_active_evidence
        records = get_task_evidence(db, worker_id, assignment_id)
        active = select_active_evidence(db, [e for e in records if e.task_instance_id == instance.id
                                             and e.checklist_item_id == evidence.checklist_item_id])
        selected = active.get(evidence.checklist_item_id)
        snapshot_for_pending = (confirmed_validation_id is not None and requested_validation_id is None
                                and evidence.lifecycle_status == "replacement_pending" and selected is not None
                                and evidence.replaces_evidence_id == selected.id)
        if (selected is None or selected.id != evidence.id) and not snapshot_for_pending:
            raise HTTPException(409, "Clarification is only available for active evidence.")
        if (confirmed_validation_id is None) == (requested_validation_id is None):
            raise HTTPException(400, "Choose either a clarification request or a snapshot confirmation.")
        validation = (
            db.query(EvidenceValidation)
            .filter(
                EvidenceValidation.evidence_id == evidence.id,
                (EvidenceValidation.requires_worker_confirmation == True)
                | (EvidenceValidation.validation_status == "needs_clarification"),
            )
            .order_by(EvidenceValidation.created_at.desc(), EvidenceValidation.id.desc())
            .first()
        )
        if not validation:
            raise HTTPException(409, "This evidence has no pending worker clarification request.")
        latest = (db.query(EvidenceValidation).filter(EvidenceValidation.evidence_id == evidence.id)
                  .order_by(EvidenceValidation.created_at.desc(), EvidenceValidation.id.desc()).first())
        if (latest is None or latest.id != (requested_validation_id or confirmed_validation_id)
                or not (latest.requires_worker_confirmation or latest.validation_status == "needs_clarification")
                or evidence.processing_status != "processed"
                or latest.extraction_fingerprint != extraction_fingerprint(
                    evidence.extracted_information, evidence.confidence, evidence.quality_flags)):
            raise HTTPException(409, "This clarification request is no longer current. Refresh the evidence.")
        if confirmed_validation_id is not None:
            if (latest is None or latest.id != confirmed_validation_id
                    or evidence.processing_status != "processed"
                    or not latest.requires_worker_confirmation
                    or latest.extraction_fingerprint != extraction_fingerprint(
                        evidence.extracted_information, evidence.confidence, evidence.quality_flags)):
                raise HTTPException(409, "This extraction cannot be confirmed through this operation.")
            existing = (
                db.query(EvidenceClarification)
                .filter(EvidenceClarification.evidence_id == evidence.id,
                        EvidenceClarification.worker_id == worker_id,
                        EvidenceClarification.confirmed_validation_id == confirmed_validation_id)
                .first()
            )
            if existing is not None:
                result = ClarificationOut.model_validate(existing)
                db.commit()
                return result
        response = EvidenceClarification(evidence_id=evidence.id, worker_id=worker_id, message=message,
                                         requested_validation_id=requested_validation_id,
                                         confirmed_validation_id=confirmed_validation_id)
        db.add(response)
        db.flush()
        result = ClarificationOut.model_validate(response)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
