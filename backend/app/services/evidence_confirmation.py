from uuid import UUID

from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.models.evidence_validation import EvidenceClarification, EvidenceValidation
from app.services.supervisor_safety import needs_human_review
from app.tools.assess_evidence_confidence import assess_technical_quality, extraction_fingerprint


def confirmable_unknown(evidence: Evidence, validation: EvidenceValidation) -> bool:
    """Only a missing extraction score may be resolved by this confirmation."""
    confirmation = (evidence.extracted_information or {}).get("confirmation")
    return (
        evidence.processing_status == "processed"
        and evidence.confidence is None
        and bool(evidence.extracted_information)
        and not needs_human_review(evidence.extracted_information)
        and not (isinstance(confirmation, dict) and confirmation.get("requires_worker_confirmation"))
        and assess_technical_quality(evidence.quality_flags) == "usable"
        and validation.validation_status == "needs_clarification"
        and validation.requires_worker_confirmation
        and not validation.requires_supervisor_review
        and bool(validation.issues)
        and all(i.get("field") == "confidence" and
                i.get("issue") == "Evidence confidence score is unavailable."
                for i in validation.issues)
        and validation.extraction_fingerprint == extraction_fingerprint(
            evidence.extracted_information, evidence.confidence, evidence.quality_flags)
    )


def has_unknown_confirmation(db: Session, evidence: Evidence) -> bool:
    if getattr(evidence, "confidence", ...) is not None or evidence.processing_status != "processed":
        return False
    latest_request = (
        db.query(EvidenceValidation)
        .filter(EvidenceValidation.evidence_id == evidence.id,
                (EvidenceValidation.requires_worker_confirmation == True)
                | (EvidenceValidation.validation_status == "needs_clarification"))
        .order_by(EvidenceValidation.created_at.desc(), EvidenceValidation.id.desc()).first()
    )
    if latest_request is None or not confirmable_unknown(evidence, latest_request):
        return False
    return db.query(EvidenceClarification).filter(
        EvidenceClarification.confirmed_validation_id == latest_request.id,
        EvidenceClarification.evidence_id == evidence.id,
        EvidenceClarification.worker_id == evidence.worker_id,
    ).first() is not None


def validation_resolves_confirmation(db, evidence, validation) -> bool:
    """Only a successful recorded reassessment or explicit snapshot confirmation resolves history."""
    if (not validation or validation.validation_status != "accepted"
            or validation.requires_worker_confirmation or validation.requires_supervisor_review):
        return False
    result = validation.completeness_result or {}
    request_id = result.get("resolved_clarification_request_id")
    if request_id:
        try:
            request_id = UUID(str(request_id))
        except (ValueError, TypeError):
            return False
        return (validation.extraction_fingerprint == extraction_fingerprint(
            evidence.extracted_information, evidence.confidence, evidence.quality_flags)
            and db.query(EvidenceClarification).filter(
                EvidenceClarification.evidence_id == evidence.id,
                EvidenceClarification.worker_id == evidence.worker_id,
                EvidenceClarification.requested_validation_id == request_id,
            ).first() is not None)
    return has_unknown_confirmation(db, evidence)

