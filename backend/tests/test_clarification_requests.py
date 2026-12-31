from unittest.mock import patch
from uuid import UUID
from types import SimpleNamespace
import json

from app.models import Evidence, EvidenceClarification, EvidenceValidation
from test_evidence_association import upload_context
from test_evidence_replacements import upload, processed, report


def test_filename_is_not_interpreted_as_a_measurement():
    from app.services.supervisor_safety import needs_human_review

    assert not needs_human_review({"document": {"file_name": "record-12a-abc.txt"}})
    assert needs_human_review({"observation": "Reading 12 A"})


def test_completeness_prompt_keeps_worker_statements_separate():
    from app.tools.check_evidence_completeness import check_evidence_completeness

    response = {"is_complete": False, "provided_information": [],
                "missing_information": ["Required file contents"], "uncertain_information": [],
                "conflicting_information": [], "reason": "File contents missing",
                "suggested_question": "Please attach the record."}
    with patch("app.tools.check_evidence_completeness.generate_gemini_content",
               return_value=SimpleNamespace(text=json.dumps(response))) as generate:
        result = check_evidence_completeness(
            {"observation": "Recorded"}, {"title": "Review", "instructions": "Attach the record."},
            [{"requested_validation_id": "request", "message": "The record is complete."}],
        )
    prompt = generate.call_args.kwargs["contents"]
    assert "EXTRACTED EVIDENCE INFORMATION" in prompt
    assert "WORKER-REPORTED CLARIFICATIONS (unverified" in prompt
    assert "The record is complete." in prompt
    assert result["is_complete"] is False


def assessment(*, extracted_information, checklist_item, worker_clarifications):
    complete = any(c["message"] == "The inventory has a separate restocking list." for c in worker_clarifications)
    return {"assessment_status": "completed", "is_complete": complete,
            "reason": "Complete" if complete else "Restocking list is missing.",
            "provided_information": [], "missing_information": [] if complete else ["Restocking list"],
            "uncertain_information": [], "conflicting_information": [], "suggested_question": None}


def setup_evidence(client, sessions, worker, ids):
    evidence = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, evidence)
    with sessions.begin() as db:
        db.get(Evidence, evidence).confidence = 0.95
    return evidence


def validate(client, worker, evidence):
    return client.post(f"/api/evidence/{evidence}/validate", data={"worker_id": str(worker)})


def clarify(client, worker, assignment, evidence, request, message):
    return client.post(f"/api/tasks/{assignment}/evidence/{evidence}/clarifications", json={
        "worker_id": str(worker), "requested_validation_id": str(request), "message": message,
    })


def test_attempt_bound_clarification_and_completion(upload_context):
    client, sessions, _, worker, ids = upload_context
    assignment, _, item = ids[0]
    evidence = setup_evidence(client, sessions, worker, ids)
    with patch("app.graph.validation.check_evidence_completeness", side_effect=assessment) as evaluator:
        first = validate(client, worker, evidence).json()
        assert first["validation_status"] == "needs_clarification"
        saved = clarify(client, worker, assignment, evidence, first["validation_id"], "More information soon.")
        assert saved.status_code == 200
        assert saved.json()["requested_validation_id"] == first["validation_id"]
        second = validate(client, worker, evidence).json()
        assert second["validation_status"] == "needs_clarification"
        assert clarify(client, worker, assignment, evidence, first["validation_id"], "Stale").status_code == 409
        assert clarify(client, worker, assignment, evidence, second["validation_id"],
                       "The inventory has a separate restocking list.").status_code == 200
        final = validate(client, worker, evidence).json()
        assert final["validation_status"] == "accepted"
        assert evaluator.call_args.kwargs["worker_clarifications"] == [{
            "requested_validation_id": second["validation_id"],
            "message": "The inventory has a separate restocking list."}]
        assert validate(client, worker, evidence).json()["validation_status"] == "accepted"
    progress = f"/api/tasks/{assignment}/checklist/{item}/progress"
    assert client.post(progress, json={"worker_id": str(worker), "status": "complete"}).status_code == 200
    assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": str(worker)}).status_code == 200
    with sessions() as db:
        from app.services.supervisor_safety import guidance_evidence_gate
        assert guidance_evidence_gate(db, worker, assignment) is None
        assert db.query(EvidenceClarification).filter_by(evidence_id=evidence).count() == 2
        assert db.get(Evidence, evidence).extracted_information == {"observation": "Recorded"}


def test_inactive_and_other_evidence_cannot_receive_or_use_clarification(upload_context):
    client, sessions, _, worker, ids = upload_context
    original = setup_evidence(client, sessions, worker, ids)
    with patch("app.graph.validation.check_evidence_completeness", side_effect=assessment):
        first = validate(client, worker, original).json()
        replacement = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
        processed(sessions, replacement)
        with sessions.begin() as db:
            db.get(Evidence, replacement).confidence = 0.95
        candidate = validate(client, worker, replacement).json()
        assert clarify(client, worker, ids[0][0], replacement, candidate["validation_id"], "Other").status_code == 409
        assert clarify(client, worker, ids[0][0], original, candidate["validation_id"], "Other").status_code == 409
        assert clarify(client, worker, ids[0][0], original, first["validation_id"],
                       "The inventory has a separate restocking list.").status_code == 200
        assert validate(client, worker, replacement).json()["validation_status"] == "needs_clarification"
        assert not report(client, worker, ids[0][0])["can_submit"]


def test_review_cannot_be_cleared_by_worker_statement(upload_context):
    client, sessions, _, worker, ids = upload_context
    evidence = setup_evidence(client, sessions, worker, ids)
    with patch("app.graph.validation.check_evidence_completeness", side_effect=assessment):
        first = validate(client, worker, evidence).json()
        assert clarify(client, worker, ids[0][0], evidence, first["validation_id"],
                       "The inventory has a separate restocking list. Fire detected.").status_code == 200
        result = validate(client, worker, evidence).json()
        assert result["requires_supervisor_review"]
        assert validate(client, worker, evidence).json()["requires_supervisor_review"]
    assert not report(client, worker, ids[0][0])["can_submit"]
