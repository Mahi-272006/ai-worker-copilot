
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.models.evidence_validation import EvidenceClarification, EvidenceValidation

from app.services.evidence import retrieve_evidence, lock_evidence_task
from app.services.active_evidence import select_active_evidence
from app.services.supervisor_safety import needs_human_review
from app.services.evidence_confirmation import confirmable_unknown, has_unknown_confirmation
from app.tools.assess_evidence_confidence import extraction_fingerprint
from app.tools.task_details import get_task_details

from app.agents.validation import ValidationAgent


def validate_evidence(
    db: Session,
    evidence_id: UUID,
    worker_id: UUID,
    require_human_review: bool = False,
    preserve_review: bool = True,
) -> dict:
    try:
        return _validate_evidence(db, evidence_id, worker_id, require_human_review, preserve_review)
    except Exception:
        db.rollback()
        raise


def _validate_evidence(
    db: Session, evidence_id: UUID, worker_id: UUID,
    require_human_review: bool, preserve_review: bool,
) -> dict:

    evidence = retrieve_evidence(
        db=db,
        evidence_id=evidence_id,
        worker_id=worker_id,
    )
    lock_evidence_task(db, evidence)

    if evidence.superseded_at is not None:
        raise HTTPException(409, "Superseded evidence cannot be revalidated.")
    original = None
    if evidence.replaces_evidence_id and evidence.replacement_activated_at is None:
        original = db.get(Evidence, evidence.replaces_evidence_id)
        if original is None or original.lifecycle_status != "current":
            raise HTTPException(409, "The original evidence is no longer current.")
        if (original.worker_id, original.assignment_id, original.task_instance_id, original.checklist_item_id) != (
            evidence.worker_id, evidence.assignment_id, evidence.task_instance_id, evidence.checklist_item_id
        ):
            raise HTTPException(409, "Replacement evidence does not match the original task item.")

    if evidence.processing_status != "processed":
        raise HTTPException(
            status_code=409,
            detail="Evidence must be processed before validation.",
        )

    if not evidence.extracted_information:
        raise HTTPException(
            status_code=409,
            detail="No extracted information is available.",
        )

    require_human_review = require_human_review or needs_human_review(evidence.extracted_information)

    task = get_task_details(
        db=db,
        worker_id=worker_id,
        assignment_id=evidence.assignment_id,
    )

    if not task:
        raise HTTPException(
            status_code=404,
            detail="Task assignment not found.",
        )

    checklist_item = None

    if evidence.checklist_item_id:

        for item in task.get("checklist", []):

            if str(item["id"]) == str(evidence.checklist_item_id):
                checklist_item = item
                break

        if not checklist_item:
            raise HTTPException(
                status_code=400,
                detail="Checklist item does not belong to this task.",
            )

    related_records = (
        db.query(Evidence)
        .filter(
            Evidence.worker_id == worker_id,
            Evidence.assignment_id == evidence.assignment_id,
            Evidence.task_instance_id == evidence.task_instance_id,
            Evidence.checklist_item_id == evidence.checklist_item_id,
        )
        .all()
    )
    active = select_active_evidence(db, related_records).get(evidence.checklist_item_id)
    if original is not None and (active is None or active.id != original.id):
        raise HTTPException(409, "The original evidence is no longer active.")
    active_validation = (db.query(EvidenceValidation)
                         .filter(EvidenceValidation.evidence_id == active.id)
                         .order_by(EvidenceValidation.created_at.desc(), EvidenceValidation.id.desc())
                         .first() if active is not None else None)
    prior_confirmation = (db.query(EvidenceValidation).filter(
        EvidenceValidation.evidence_id == active.id,
        (EvidenceValidation.requires_worker_confirmation == True)
        | (EvidenceValidation.validation_status == "needs_clarification"),
    ).first() if active is not None else None)
    comparable = (active is not None and active.processing_status == "processed"
                  and active_validation is not None and active_validation.validation_status == "accepted"
                  and not active_validation.requires_worker_confirmation
                  and not active_validation.requires_supervisor_review
                  and (prior_confirmation is None or has_unknown_confirmation(db, active)))

    related_evidence = [
        {
            "id": str(item.id),
            "extracted_information": item.extracted_information or {},
        }
        for item in ([active] if comparable else [])
        if item.processing_status == "processed" and item.id != evidence.id
        # A replacement is expected to differ from the record it replaces.
        and (original is None or item.id != original.id)
    ]

    evidence_data = {
        "id": str(evidence.id),
        "evidence_type": evidence.evidence_type,
        "extracted_information": evidence.extracted_information,
        "confidence": evidence.confidence,
        "quality_flags": evidence.quality_flags,
        "worker_confirmed_unknown": has_unknown_confirmation(db, evidence),
    }

    latest = (db.query(EvidenceValidation).filter(EvidenceValidation.evidence_id == evidence.id)
              .order_by(EvidenceValidation.created_at.desc(), EvidenceValidation.id.desc()).first())
    fingerprint = extraction_fingerprint(evidence.extracted_information, evidence.confidence, evidence.quality_flags)
    request_id = None
    unresolved_request = False
    if latest is not None:
        previous_result = latest.completeness_result or {}
        if latest.validation_status == "needs_clarification" or latest.requires_worker_confirmation:
            if not confirmable_unknown(evidence, latest):
                request_id = latest.id
                unresolved_request = True
            elif previous_result.get("is_complete") is True:
                request_id = previous_result.get("clarification_request_id")
        elif latest.validation_status == "accepted":
            request_id = previous_result.get("resolved_clarification_request_id")

    worker_clarifications = []
    if request_id:
        try:
            request_id = UUID(str(request_id))
        except ValueError:
            request_id = None
        request = db.get(EvidenceValidation, request_id) if request_id else None
        if request and request.evidence_id == evidence.id and request.extraction_fingerprint == fingerprint:
            responses = (db.query(EvidenceClarification).filter(
                EvidenceClarification.evidence_id == evidence.id,
                EvidenceClarification.worker_id == worker_id,
                EvidenceClarification.requested_validation_id == request.id,
            ).order_by(EvidenceClarification.created_at, EvidenceClarification.id).all())
            worker_clarifications = [{"requested_validation_id": str(request.id), "message": r.message}
                                     for r in responses]
        else:
            request_id = None

    agent = ValidationAgent()

    result = agent.validate(
        evidence=evidence_data,
        checklist_item=checklist_item,
        related_evidence=related_evidence,
        worker_clarifications=worker_clarifications,
    )

    # The compatibility argument cannot disable an unresolved review.
    prior_review = (
        db.query(EvidenceValidation)
        .filter(
            EvidenceValidation.evidence_id == evidence.id,
            (EvidenceValidation.requires_supervisor_review == True)
            | (EvidenceValidation.validation_status == "requires_supervisor_review"),
        )
        .first()
    )
    require_human_review = require_human_review or prior_review is not None
    if (unresolved_request and not worker_clarifications and not require_human_review
            and not result.get("requires_supervisor_review")):
        result["validation_status"] = "needs_clarification"
        result["requires_worker_confirmation"] = True
        result["issues"].append({
            "field": "worker_confirmation",
            "issue": "The current clarification request still needs a worker response.",
            "severity": "medium",
        })

    if require_human_review:
        result["validation_status"] = "requires_supervisor_review"
        result["requires_supervisor_review"] = True
        if needs_human_review(evidence.extracted_information):
            result["requires_worker_confirmation"] = True
        result["issues"].append({
            "field": "human_review",
            "issue": "Human verification is required before proceeding.",
            "severity": "high",
        })

    confirmation = evidence.extracted_information.get("confirmation")
    if isinstance(confirmation, dict) and confirmation.get("requires_worker_confirmation"):
        result["requires_worker_confirmation"] = True
        if not require_human_review and not result.get("requires_supervisor_review"):
            result["validation_status"] = "needs_clarification"
        result["issues"].append({
            "field": "worker_confirmation",
            "issue": "The voice information requires worker confirmation.",
            "severity": "medium",
        })

    completeness = dict(result.get("completeness_result") or {})
    if worker_clarifications:
        completeness["clarification_request_id"] = str(request_id)
        if result["validation_status"] == "accepted" and not result["requires_worker_confirmation"] and not result["requires_supervisor_review"]:
            completeness["resolved_clarification_request_id"] = str(request_id)
    if any(needs_human_review(c["message"]) for c in worker_clarifications):
        result["validation_status"] = "requires_supervisor_review"
        result["requires_supervisor_review"] = True
        result["issues"].append({"field": "human_review", "issue": "Worker information requires human verification.",
                                 "severity": "high"})
        completeness.pop("resolved_clarification_request_id", None)
    validation_record = EvidenceValidation(
        evidence_id=evidence.id,
        created_at=datetime.now(timezone.utc),
        extraction_fingerprint=extraction_fingerprint(
            evidence.extracted_information, evidence.confidence, evidence.quality_flags
        ),
        validation_status=result["validation_status"],
        checks_passed=result["checks_passed"],
        issues=result["issues"],
        completeness_result=completeness,
        requires_worker_confirmation=result[
            "requires_worker_confirmation"
        ],
        requires_supervisor_review=result[
            "requires_supervisor_review"
        ],
    )

    db.add(validation_record)
    # Keep the original current until the replacement independently passes.
    # The task lock serializes competing validations and uploads.
    if (original is not None and result["validation_status"] == "accepted"
            and not result["requires_worker_confirmation"] and not result["requires_supervisor_review"]):
        activated_at = datetime.now(timezone.utc)
        # Preserve the original file's timestamps while recording supersession.
        db.execute(update(Evidence).where(Evidence.id == original.id).values(
            superseded_at=activated_at, updated_at=Evidence.updated_at,
        ))
        evidence.replacement_activated_at = activated_at
    db.flush()
    response = {
        "validation_id": validation_record.id,
        "evidence_id": evidence.id,
        "validation_status": validation_record.validation_status,
        "checks_passed": validation_record.checks_passed,
        "issues": validation_record.issues,
        "completeness_result": validation_record.completeness_result,
        "requires_worker_confirmation": (
            validation_record.requires_worker_confirmation
        ),
        "requires_supervisor_review": (
            validation_record.requires_supervisor_review
        ),
    }
    db.commit()
    return response
