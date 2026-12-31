"""Select the active evidence slot without changing historical records."""

from datetime import timezone

from app.models import EvidenceValidation


def select_active_evidence(db, records, validations=None):
    """Return one stable current record per checklist item.

    Legacy duplicate current records remain visible. Prefer the earliest accepted
    record, then the oldest upload (ID breaks timestamp ties). Pending replacements
    and superseded records never occupy the active slot.
    """
    from app.services.evidence_confirmation import validation_resolves_confirmation

    records = list(records)
    if validations is None:
        validations = (db.query(EvidenceValidation)
                       .filter(EvidenceValidation.evidence_id.in_([e.id for e in records]))
                       .order_by(EvidenceValidation.created_at.desc(), EvidenceValidation.id.desc()).all()
                       if records else [])
    latest = {}
    confirmations = set()
    first_acceptance = {}
    def timestamp(value):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).timestamp()

    for validation in validations:
        latest.setdefault(validation.evidence_id, validation)
        if validation.validation_status == "accepted":
            first_acceptance[validation.evidence_id] = min(
                first_acceptance.get(validation.evidence_id, float("inf")), timestamp(validation.created_at)
            )
        if validation.requires_worker_confirmation or validation.validation_status == "needs_clarification":
            confirmations.add(validation.evidence_id)

    def accepted(record):
        validation = latest.get(record.id)
        return bool(record.processing_status == "processed" and validation
                    and validation.validation_status == "accepted"
                    and not validation.requires_worker_confirmation
                    and not validation.requires_supervisor_review
                    and (record.id not in confirmations or validation_resolves_confirmation(db, record, validation)))

    selected = {}
    def priority(record):
        is_accepted = accepted(record)
        return (not is_accepted, first_acceptance.get(record.id, float("inf")) if is_accepted else 0,
                timestamp(record.created_at), str(record.id))

    for record in sorted(records, key=priority):
        if record.checklist_item_id is not None and record.lifecycle_status == "current":
            selected.setdefault(record.checklist_item_id, record)
    return selected
