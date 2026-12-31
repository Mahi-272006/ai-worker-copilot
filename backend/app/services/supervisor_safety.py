import re
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.evidence_validation import EvidenceValidation
from app.services.evidence import retrieve_task_evidence

MEASUREMENT_KEY = re.compile(
    r"measurement|voltage|current|temperature|pressure|resistance|frequency|reading",
    re.IGNORECASE,
)
MEASUREMENT_UNIT = re.compile(
    r"\d+(?:\.\d+)?\s*(?:kV|mV|V|mA|A|°C|bar|psi|ohms?|Hz)\b",
    re.IGNORECASE,
)


def needs_human_review(value: Any, key: str = "") -> bool:
    """Conservatively flag extracted readings and unresolved uncertainty."""
    if value is None or value is False or value == "" or value == [] or value == {}:
        return False
    if MEASUREMENT_KEY.search(key) or key.lower() in {
        "uncertainty_notes", "uncertainties", "uncertain", "uncertain_information", "conflicting_information",
    }:
        return True
    if key.lower() == "status" and value == "uncertain":
        return True
    if isinstance(value, dict):
        # Extractors may represent a reading as {field/type, value, unit}.
        label = value.get("field") or value.get("type") or value.get("name")
        if "value" in value and (
            (isinstance(label, str) and MEASUREMENT_KEY.search(label))
            or (isinstance(value.get("unit"), str)
                and MEASUREMENT_UNIT.search(f"1 {value['unit']}"))
        ):
            return True
        # File names can contain UUID fragments resembling measurement units.
        # They describe the file, not a reading in its contents.
        return any(needs_human_review(v, str(k)) for k, v in value.items()
                   if str(k).lower() != "file_name")
    if isinstance(value, list):
        return any(needs_human_review(v) for v in value)
    return isinstance(value, str) and bool(MEASUREMENT_UNIT.search(value))


def guidance_evidence_gate(db: Session, worker_id: UUID, assignment_id: UUID) -> str | None:
    """Check the latest submission per checklist item before giving next-step guidance."""
    from app.services.evidence_confirmation import validation_resolves_confirmation
    from app.services.active_evidence import select_active_evidence
    records = retrieve_task_evidence(db, worker_id, assignment_id)
    if not records:
        return None

    validations = (
        db.query(EvidenceValidation)
        .filter(EvidenceValidation.evidence_id.in_([record.id for record in records]))
        .order_by(EvidenceValidation.created_at.desc(), EvidenceValidation.id.desc())
        .all()
    )
    # There is no review-resolution workflow. A later acceptance cannot clear
    # a previous review requirement or an extracted reading.
    if any(needs_human_review(record.extracted_information) for record in records):
        return "review"
    if any(v.requires_supervisor_review or v.validation_status == "requires_supervisor_review"
           for v in validations):
        return "review"

    latest_validation = {}
    confirmation_ids = set()
    for validation in validations:
        latest_validation.setdefault(validation.evidence_id, validation)
        if validation.requires_worker_confirmation or validation.validation_status == "needs_clarification":
            confirmation_ids.add(validation.evidence_id)

    for record in records:
        # Unlinked evidence cannot establish which checklist item was validated.
        if record.checklist_item_id is None:
            return "clarification"
    active = select_active_evidence(db, records, validations)
    for record in active.values():
        validation = latest_validation.get(record.id)
        if (record.processing_status != "processed" or not validation
                or validation.validation_status != "accepted"
                or (record.id in confirmation_ids and not validation_resolves_confirmation(db, record, validation))):
            return "clarification"
    return None
