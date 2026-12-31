from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.models import Evidence, EvidenceValidation, EvidenceClarification
from app.services.evidence_processing import (
    ABANDONED_AFTER, MAX_PROCESSING_ATTEMPTS, claim_processing, finalize_processing,
)
from test_evidence_association import upload_context
from test_evidence_replacements import upload, validate, processed, report


def upload_type(client, worker, ids, kind):
    assignment, instance, item = ids
    filename, mime = {"image": ("sample.png", "image/png"), "document": ("sample.txt", "text/plain"),
                      "audio": ("sample.wav", "audio/wav")}[kind]
    response = client.post("/api/evidence/upload", data={
        "worker_id": str(worker), "assignment_id": str(assignment), "task_instance_id": str(instance),
        "checklist_item_id": str(item), "evidence_type": kind,
    }, files={"file": (filename, b"fixture", mime)})
    assert response.status_code == 200
    return UUID(response.json()["evidence_id"])


@pytest.mark.parametrize("kind", ["image", "document", "audio"])
def test_failed_processing_retries_same_file(upload_context, monkeypatch, kind):
    client, sessions, directory, worker, ids = upload_context
    evidence = upload_type(client, worker, ids[0], kind)
    modules = {"image": "image_evidence_integration", "document": "document_evidence_integration",
               "audio": "voice_evidence"}
    monkeypatch.setattr(f"app.services.{modules[kind]}.EVIDENCE_DIR", directory)
    with ExitStack() as stack:
        if kind == "image":
            stack.enter_context(patch("app.services.image_evidence_integration.analyze_uploaded_image",
                side_effect=[{"status": "failed"}, {"status": "success", "quality": {"status": "success"},
                                                    "visual_analysis": {"visible_observations": ["record"]}}]))
        elif kind == "document":
            stack.enter_context(patch("app.services.document_evidence_integration.analyze_uploaded_document",
                side_effect=[{"status": "failed"}, {"status": "success", "ocr": {"status": "success"},
                                                    "extraction": {"status": "success"}}]))
        else:
            stack.enter_context(patch("app.services.voice_evidence.check_audio_quality", side_effect=[
                {"status": "failed"}, {"status": "success", "usable": True}]))
            stack.enter_context(patch("app.services.voice_evidence.transcribe_audio",
                                      return_value={"status": "success", "transcript": "record"}))
            stack.enter_context(patch("app.services.voice_evidence.assess_transcription_confidence", return_value={}))
            stack.enter_context(patch("app.services.voice_evidence.extract_voice_information",
                                      return_value={"status": "success"}))
        url = f"/api/evidence/{evidence}/process"
        assert client.post(url, data={"worker_id": str(worker)}).json()["processing_status"] == "failed"
        with sessions() as db:
            first = db.get(Evidence, evidence)
            first_id, path = first.processing_attempt_id, first.storage_path
            assert first.processing_attempt_count == 1
        assert client.post(url, data={"worker_id": str(worker)}).json()["processing_status"] == "processed"
    with sessions() as db:
        record = db.get(Evidence, evidence)
        assert record.processing_attempt_count == 2 and record.processing_attempt_id != first_id
        assert record.storage_path == path
        assert db.query(Evidence).count() == 1
        assert db.query(EvidenceValidation).count() == 0
    assert len(list(directory.iterdir())) == 1


def test_recovery_age_legacy_and_fencing(upload_context):
    client, sessions, _, worker, ids = upload_context
    evidence = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    with sessions() as db:
        old, _ = claim_processing(db, evidence, worker)
        with pytest.raises(HTTPException) as exc:
            claim_processing(db, evidence, worker, recover_abandoned=True)
        assert exc.value.status_code == 409
    with sessions.begin() as db:
        row = db.get(Evidence, evidence)
        row.processing_started_at = datetime.now(timezone.utc) - ABANDONED_AFTER - timedelta(minutes=1)
    with sessions() as db:
        new, _ = claim_processing(db, evidence, worker, recover_abandoned=True)
        assert new != old
        finalize_processing(db, evidence, worker, new, {"processing_status": "processed",
                            "extracted_information": {"observation": "new"}, "quality_flags": {"new": True}})
        for status in ("processed", "failed"):
            with pytest.raises(HTTPException) as exc:
                finalize_processing(db, evidence, worker, old, {"processing_status": status,
                                    "extracted_information": {"observation": "old"}, "quality_flags": {"old": True}})
            assert exc.value.status_code == 409
        row = db.get(Evidence, evidence)
        assert row.processing_status == "processed" and row.extracted_information == {"observation": "new"}
        assert row.quality_flags == {"new": True}
    with sessions.begin() as db:
        row = db.get(Evidence, evidence)
        row.processing_status, row.processing_started_at, row.processing_attempt_id = "processing", None, None
    with sessions() as db, pytest.raises(HTTPException) as exc:
        claim_processing(db, evidence, worker, recover_abandoned=True)
    assert exc.value.status_code == 409 and "legacy" in exc.value.detail


@pytest.mark.parametrize("reason", ["missing", "outside", "component"])
def test_early_failure_is_persisted(upload_context, monkeypatch, reason):
    client, sessions, directory, worker, ids = upload_context
    evidence = upload_type(client, worker, ids[0], "image" if reason == "component" else "document")
    monkeypatch.setattr("app.services.document_evidence_integration.EVIDENCE_DIR", directory)
    monkeypatch.setattr("app.services.image_evidence_integration.EVIDENCE_DIR", directory)
    with sessions.begin() as db:
        row = db.get(Evidence, evidence)
        if reason == "missing":
            row.storage_path = str(directory / "missing.txt")
        elif reason == "outside":
            row.storage_path = str(directory.parent / "outside.txt")
    if reason == "component":
        from app.services.image_evidence_integration import process_image_evidence
        with sessions() as db:
            result = process_image_evidence(db, evidence, worker, expected_component=None)
    else:
        result = client.post(f"/api/evidence/{evidence}/process", data={"worker_id": str(worker)}).json()
    assert result["processing_status"] == "failed"
    with sessions() as db:
        row = db.get(Evidence, evidence)
        assert row.processing_status == "failed" and row.quality_flags["processing_error"]


def test_limit_and_protected_history(upload_context):
    client, sessions, _, worker, ids = upload_context
    evidence = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    with sessions.begin() as db:
        row = db.get(Evidence, evidence)
        row.processing_status, row.processing_attempt_count = "failed", MAX_PROCESSING_ATTEMPTS
    with sessions() as db, pytest.raises(HTTPException) as exc:
        claim_processing(db, evidence, worker)
    assert "limit" in exc.value.detail
    with sessions.begin() as db:
        row = db.get(Evidence, evidence)
        row.processing_attempt_count = 0
        v = EvidenceValidation(evidence_id=evidence, validation_status="requires_supervisor_review",
                               requires_supervisor_review=True)
        db.add(v)
        db.add(EvidenceClarification(evidence_id=evidence, worker_id=worker, message="History"))
    with sessions() as db, pytest.raises(HTTPException):
        claim_processing(db, evidence, worker)
    with sessions() as db:
        assert db.query(EvidenceValidation).count() == db.query(EvidenceClarification).count() == 1


def test_legacy_clarification_without_validation_is_protected(upload_context):
    client, sessions, _, worker, ids = upload_context
    evidence = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    with sessions.begin() as db:
        db.get(Evidence, evidence).processing_status = "failed"
        db.add(EvidenceClarification(evidence_id=evidence, worker_id=worker, message="Legacy history"))
    with sessions() as db, pytest.raises(HTTPException) as exc:
        claim_processing(db, evidence, worker)
    assert exc.value.status_code == 409
    with sessions() as db:
        assert db.get(Evidence, evidence).processing_attempt_count == 0


def test_exception_is_persisted_without_raw_details(upload_context, monkeypatch):
    client, sessions, directory, worker, ids = upload_context
    evidence = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    monkeypatch.setattr("app.services.document_evidence_integration.EVIDENCE_DIR", directory)
    with patch("app.services.document_evidence_integration.analyze_uploaded_document",
               side_effect=ValueError("private provider details")):
        from app.services.document_evidence_integration import process_document_evidence
        with sessions() as db, pytest.raises(RuntimeError, match="Evidence processing failed"):
            process_document_evidence(db, evidence, worker)
    with sessions() as db:
        row = db.get(Evidence, evidence)
        assert row.processing_status == "failed"
        assert "private" not in str(row.quality_flags)


def test_replacement_processing_and_late_submission(upload_context):
    client, sessions, _, worker, ids = upload_context
    assignment, _, item = ids[0]
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    assert validate(client, worker, original).status_code == 200
    candidate = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    with sessions() as db:
        attempt, _ = claim_processing(db, candidate, worker)
        finalize_processing(db, candidate, worker, attempt, {"processing_status": "failed"})
        retry, _ = claim_processing(db, candidate, worker)
        finalize_processing(db, candidate, worker, retry, {"processing_status": "processed",
                            "extracted_information": {"observation": "recorded"}})
    result = report(client, worker, assignment)
    assert next(e for e in result["evidence"] if e["evidence_id"] == str(original))["is_active"]
    assert next(e for e in result["evidence"] if e["evidence_id"] == str(candidate))["lifecycle_status"] == "replacement_pending"
    assert validate(client, worker, candidate).status_code == 200
    with sessions() as db, pytest.raises(HTTPException):
        claim_processing(db, original, worker)


def test_finalization_rejects_submitted_task(upload_context):
    client, sessions, _, worker, ids = upload_context
    assignment, _, item = ids[0]
    original = UUID(upload(client, worker, ids[0]).json()["evidence_id"])
    processed(sessions, original)
    assert validate(client, worker, original).status_code == 200
    candidate = UUID(upload(client, worker, ids[0], replaces=original).json()["evidence_id"])
    with sessions() as db:
        attempt, _ = claim_processing(db, candidate, worker)
    assert client.post(f"/api/tasks/{assignment}/checklist/{item}/progress",
                       json={"worker_id": str(worker), "status": "complete"}).status_code == 200
    assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": str(worker)}).status_code == 200
    with sessions() as db, pytest.raises(HTTPException) as exc:
        finalize_processing(db, candidate, worker, attempt, {"processing_status": "processed"})
    assert exc.value.status_code == 409
    with sessions() as db:
        assert db.get(Evidence, candidate).processing_status == "processing"
        assert db.get(Evidence, original).superseded_at is None
