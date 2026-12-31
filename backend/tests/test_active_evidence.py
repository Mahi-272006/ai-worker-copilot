from uuid import UUID
from unittest.mock import patch
from datetime import timedelta

from app.models import Evidence, EvidenceValidation
from test_evidence_association import upload_context
from test_evidence_replacements import upload, processed, validate, report


def test_ordinary_upload_cannot_displace_accepted_evidence(upload_context):
    client, sessions, directory, worker, ids = upload_context
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    assert validate(client, worker, original).json()["validation_status"] == "accepted"
    with patch("app.services.evidence.save_evidence_file") as save:
        assert upload(client, worker, ids[0]).status_code == 409
        save.assert_not_called()
    result = report(client, worker, ids[0][0])
    assert len(result["evidence"]) == 1 and result["evidence"][0]["is_active"]
    assert len(list(directory.iterdir())) == 1


def test_legacy_duplicates_prefer_accepted_and_submission_uses_it(upload_context):
    client, sessions, _, worker, ids = upload_context
    assignment, instance, item = ids[0]
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    assert validate(client, worker, original).status_code == 200
    with sessions.begin() as db:
        extra = Evidence(worker_id=worker, assignment_id=assignment, task_instance_id=instance,
                         checklist_item_id=item, evidence_type="document", original_filename="legacy.txt",
                         storage_path="legacy", mime_type="text/plain", file_size=1, processing_status="pending")
        db.add(extra)
        db.flush()
        extra_id = extra.id
    result = report(client, worker, assignment)
    assert {e["evidence_id"] for e in result["evidence"] if e["is_active"]} == {str(original)}
    assert not any(b["code"] == "validation_unresolved" for b in result["blockers"])
    assert client.post(f"/api/tasks/{assignment}/checklist/{item}/progress",
                       json={"worker_id": str(worker), "status": "complete"}).status_code == 200
    assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": str(worker)}).status_code == 200
    with sessions() as db:
        assert db.get(Evidence, extra_id).processing_status == "pending"


def test_replacement_and_history_are_not_consistency_comparisons(upload_context):
    client, sessions, _, worker, ids = upload_context
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    assert validate(client, worker, original).status_code == 200
    first = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    second = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    processed(sessions, first)
    processed(sessions, second)
    seen = []
    def accept(**kwargs):
        seen.append(kwargs["related_evidence"])
        return {"validation_status": "accepted", "checks_passed": [], "issues": [],
                "requires_worker_confirmation": False, "requires_supervisor_review": False}
    with patch("app.services.validation.ValidationAgent.validate", side_effect=accept):
        response = client.post(f"/api/evidence/{first}/validate", data={"worker_id": str(worker)})
        # Revalidation must also exclude the now-superseded original and pending sibling.
        again = client.post(f"/api/evidence/{first}/validate", data={"worker_id": str(worker)})
    assert response.status_code == again.status_code == 200 and seen == [[], []]
    result = report(client, worker, ids[0][0])
    assert {e["evidence_id"] for e in result["evidence"] if e["is_active"]} == {str(first)}
    assert {e["evidence_id"]: e["lifecycle_status"] for e in result["evidence"]} == {
        str(original): "superseded", str(first): "current", str(second): "replacement_pending"}
    with sessions() as db:
        assert db.query(EvidenceValidation).filter_by(evidence_id=original).count() == 1


def test_late_acceptance_of_older_legacy_upload_does_not_displace_active(upload_context):
    client, sessions, _, worker, ids = upload_context
    assignment, instance, item = ids[0]
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    validate(client, worker, original)
    with sessions.begin() as db:
        old = Evidence(worker_id=worker, assignment_id=assignment, task_instance_id=instance,
                       checklist_item_id=item, evidence_type="document", original_filename="old.txt",
                       storage_path="legacy", mime_type="text/plain", file_size=1,
                       processing_status="processed", extracted_information={"observation": "old"})
        db.add(old)
        db.flush()
        old.created_at = db.get(Evidence, original).created_at - timedelta(days=1)
        old_id = old.id
    assert validate(client, worker, old_id).status_code == 200
    result = report(client, worker, assignment)
    assert {e["evidence_id"] for e in result["evidence"] if e["is_active"]} == {str(original)}


def test_pending_replacement_keeps_original_and_review_history(upload_context):
    client, sessions, _, worker, ids = upload_context
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    validate(client, worker, original)
    with sessions.begin() as db:
        db.add(EvidenceValidation(evidence_id=original, validation_status="requires_supervisor_review",
                                  checks_passed=[], issues=[], requires_supervisor_review=True))
    replacement = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    before = report(client, worker, ids[0][0])
    assert next(e for e in before["evidence"] if e["evidence_id"] == str(original))["is_active"]
    processed(sessions, replacement)
    validate(client, worker, replacement)
    after = report(client, worker, ids[0][0])
    assert after["requires_supervisor_review"] and not after["can_submit"]
    assert any(b["evidence_id"] == str(original) and b["code"] == "supervisor_review" for b in after["blockers"])
