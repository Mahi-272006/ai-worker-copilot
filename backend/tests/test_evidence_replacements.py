from datetime import datetime, timezone
from unittest.mock import patch
from uuid import UUID

from sqlalchemy import select

from app.models import Evidence, EvidenceValidation, EvidenceClarification
from test_evidence_association import upload_context


def upload(client, worker, ids, *, replaces=None, item=None, assignment=None):
    a, instance, i = ids
    data = {"worker_id": str(worker), "assignment_id": str(assignment or a),
            "task_instance_id": str(instance), "checklist_item_id": str(item or i),
            "evidence_type": "document"}
    if replaces:
        data["replaces_evidence_id"] = str(replaces)
    return client.post("/api/evidence/upload", data=data, files={"file": ("record.txt", b"record", "text/plain")})


def processed(sessions, evidence_id):
    with sessions.begin() as db:
        record = db.get(Evidence, evidence_id)
        record.processing_status = "processed"
        record.extracted_information = {"observation": "Recorded"}
        record.quality_flags = {"ocr_status": "success", "extraction_status": "success"}


def validate(client, worker, evidence_id):
    decision = {"validation_status": "accepted", "checks_passed": [], "issues": [],
                "requires_worker_confirmation": False, "requires_supervisor_review": False}
    with patch("app.services.validation.ValidationAgent.validate", return_value=decision):
        return client.post(f"/api/evidence/{evidence_id}/validate", data={"worker_id": str(worker)})


def report(client, worker, assignment):
    return client.get(f"/api/tasks/{assignment}/report", params={"worker_id": str(worker)}).json()


def test_replacement_activates_only_after_independent_acceptance(upload_context):
    client, sessions, directory, worker, ids = upload_context
    assignment, instance, item = ids[0]
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    assert validate(client, worker, original).json()["validation_status"] == "accepted"
    with sessions.begin() as db:
        validation = db.scalar(select(EvidenceValidation).where(EvidenceValidation.evidence_id == original))
        db.add(EvidenceClarification(evidence_id=original, worker_id=worker, message="Original note"))
        original_created = db.get(Evidence, original).created_at
        original_updated = db.get(Evidence, original).updated_at
        validation_id = validation.id
    replacement = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    before = report(client, worker, assignment)
    assert {e["evidence_id"]: e["lifecycle_status"] for e in before["evidence"]} == {
        str(original): "current", str(replacement): "replacement_pending"}
    assert validate(client, worker, replacement).status_code == 409
    processed(sessions, replacement)
    assert validate(client, worker, replacement).json()["validation_status"] == "accepted"
    after = report(client, worker, assignment)
    assert {e["evidence_id"]: e["lifecycle_status"] for e in after["evidence"]} == {
        str(original): "superseded", str(replacement): "current"}
    with sessions() as db:
        assert db.get(Evidence, original).created_at == original_created
        assert db.get(Evidence, original).updated_at == original_updated
        assert db.get(EvidenceValidation, validation_id).evidence_id == original
        assert db.scalar(select(EvidenceClarification).where(EvidenceClarification.evidence_id == original)).message == "Original note"
        assert db.get(Evidence, replacement).replaces_evidence_id == original
    assert len(list(directory.iterdir())) == 2


def test_mismatched_replacement_rejected_before_storage(upload_context):
    client, sessions, directory, worker, ids = upload_context
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    with patch("app.services.evidence.save_evidence_file") as save:
        assert upload(client, worker, ids[1], replaces=original).status_code == 404
        assert upload(client, worker, ids[0], replaces=original, item=ids[1][2]).status_code == 404
        save.assert_not_called()
    assert len(list(directory.iterdir())) == 1


def test_superseded_acceptance_cannot_satisfy_current_and_review_persists(upload_context):
    client, sessions, _, worker, ids = upload_context
    assignment, _, _ = ids[0]
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    assert validate(client, worker, original).status_code == 200
    with sessions.begin() as db:
        db.add(EvidenceValidation(evidence_id=original, validation_status="requires_supervisor_review",
                                  checks_passed=[], issues=[], requires_supervisor_review=True))
    replacement = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    processed(sessions, replacement)
    assert validate(client, worker, replacement).json()["validation_status"] == "accepted"
    # A later accepted replacement does not clear the original review.
    result = report(client, worker, assignment)
    assert result["requires_supervisor_review"]
    assert any(b["code"] == "supervisor_review" and b["evidence_id"] == str(original) for b in result["blockers"])
    # An accepted historical record cannot satisfy the item when its successor is unresolved.
    with sessions.begin() as db:
        current = db.get(Evidence, replacement)
        current.processing_status = "failed"
    result = report(client, worker, assignment)
    assert any(b["code"] == "evidence_processing" and b["evidence_id"] == str(replacement) for b in result["blockers"])


def test_failed_candidate_keeps_original_current_and_competing_candidate_cannot_activate(upload_context):
    client, sessions, _, worker, ids = upload_context
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    assert validate(client, worker, original).status_code == 200
    first = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    second = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    with sessions.begin() as db:
        db.get(Evidence, first).processing_status = "failed"
    assert validate(client, worker, first).status_code == 409
    assert next(e for e in report(client, worker, ids[0][0])["evidence"]
                if e["evidence_id"] == str(original))["lifecycle_status"] == "current"
    processed(sessions, second)
    assert validate(client, worker, second).status_code == 200
    processed(sessions, first)
    assert validate(client, worker, first).status_code == 409
