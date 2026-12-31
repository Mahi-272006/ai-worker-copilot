from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import Worker, TaskTemplate, ChecklistItem, TaskAssignment, TaskInstance, Evidence
from app.services.evidence import prepare_evidence_reprocessing
from app.services.document_evidence_integration import process_document_evidence
from app.services.image_evidence_integration import process_image_evidence
from app.services.voice_evidence import process_voice_evidence
from app.services.task_workflow import record_clarification, submit_task, task_report, update_progress
from app.services.validation import validate_evidence
from app.tools.assess_evidence_confidence import assess_evidence_confidence


QUALITY = {
    "image": {"image_quality": {"status": "success", "usable": True, "warnings": [], "quality_flags": []},
              "image_suitability": "suitable", "component_match": "match"},
    "audio": {"audio_quality": {"status": "success", "usable": True, "warnings": []},
              "transcription_assessment": "no_obvious_issues", "transcription_warnings": []},
    "document": {"document_type": "text", "page_count": 1, "ocr_status": "success",
                 "extraction_status": "success", "document_warnings": []},
}
COMPLETE = {"assessment_status": "completed", "is_complete": True, "reason": "Complete",
            "missing_information": [], "uncertain_information": [], "conflicting_information": []}


@pytest.fixture
def lifecycle():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        now = datetime.now(timezone.utc)
        worker = Worker(employee_id="confidence-test", name="Test", role="Technician", region="North")
        item = ChecklistItem(position=0, title="Record condition", instructions="Record visible condition.",
                             requires_evidence=True)
        template = TaskTemplate(version=1, title="Inspection", description="Test", items=[item])
        assignment = TaskAssignment(worker=worker, template=template, assigned_at=now,
                                    due_at=now + timedelta(days=1), location="Site", priority="High")
        instance = TaskInstance(assignment=assignment)
        db.add(instance)
        db.commit()
        yield db, worker, assignment, instance, item
    engine.dispose()


def add_evidence(lifecycle, modality, confidence=None, information=None, flags=None):
    db, worker, assignment, instance, item = lifecycle
    evidence = Evidence(worker_id=worker.id, assignment_id=assignment.id, task_instance_id=instance.id,
                        checklist_item_id=item.id, evidence_type=modality, original_filename="sample",
                        storage_path="sample", mime_type="application/octet-stream", file_size=4,
                        processing_status="processed", extracted_information=information or {"observation": "visible"},
                        confidence=confidence, quality_flags=QUALITY[modality] if flags is None else flags)
    db.add(evidence)
    db.commit()
    return evidence


@pytest.mark.parametrize("modality", QUALITY)
def test_quality_metadata_and_known_confidence(lifecycle, modality):
    db, worker, assignment, _, item = lifecycle
    evidence = add_evidence(lifecycle, modality, confidence=0.91)
    with patch("app.graph.validation.check_evidence_completeness", return_value=COMPLETE):
        result = validate_evidence(db, evidence.id, worker.id)
    assert result["validation_status"] == "accepted"
    assert "technical_quality_usable" in result["checks_passed"]
    update_progress(db, worker.id, assignment.id, item.id, "complete")
    assert submit_task(db, worker.id, assignment.id).status == "submitted"


@pytest.mark.parametrize("modality", QUALITY)
def test_unknown_requires_explicit_snapshot_confirmation(lifecycle, modality):
    db, worker, assignment, _, item = lifecycle
    evidence = add_evidence(lifecycle, modality)
    with patch("app.graph.validation.check_evidence_completeness", return_value=COMPLETE):
        result = validate_evidence(db, evidence.id, worker.id)
        assert result["validation_status"] == "needs_clarification"
        record_clarification(db, worker.id, assignment.id, evidence.id, "Free text alone",
                             requested_validation_id=result["validation_id"])
        with pytest.raises(HTTPException):
            update_progress(db, worker.id, assignment.id, item.id, "complete")
        record_clarification(db, worker.id, assignment.id, evidence.id, "I confirm this extraction.",
                             result["validation_id"])
        assert evidence.confidence is None
        assert validate_evidence(db, evidence.id, worker.id)["validation_status"] == "accepted"
    update_progress(db, worker.id, assignment.id, item.id, "complete")
    assert submit_task(db, worker.id, assignment.id).status == "submitted"


def test_quality_failure_and_low_confidence_stay_blocked(lifecycle):
    db, worker, assignment, _, item = lifecycle
    evidence = add_evidence(lifecycle, "image", confidence=0.4)
    with patch("app.graph.validation.check_evidence_completeness", return_value=COMPLETE):
        result = validate_evidence(db, evidence.id, worker.id)
    assert result["requires_worker_confirmation"]
    record_clarification(db, worker.id, assignment.id, evidence.id, "Confirmed", result["validation_id"])
    with patch("app.graph.validation.check_evidence_completeness", return_value=COMPLETE):
        assert validate_evidence(db, evidence.id, worker.id)["validation_status"] != "accepted"
    with pytest.raises(HTTPException):
        submit_task(db, worker.id, assignment.id)
    quality = assess_evidence_confidence(0.95, {"image_quality": {"status": "success", "usable": False}})
    assert quality["requires_worker_confirmation"]


def test_review_survives_confirmation_and_revalidation(lifecycle):
    db, worker, assignment, _, item = lifecycle
    evidence = add_evidence(lifecycle, "audio", confidence=0.95,
                            information={"measurements": [{"value": 12, "unit": "V"}]})
    with patch("app.graph.validation.check_evidence_completeness", return_value=COMPLETE):
        result = validate_evidence(db, evidence.id, worker.id)
        assert result["validation_status"] == "requires_supervisor_review"
        assert result["requires_worker_confirmation"]
        record_clarification(db, worker.id, assignment.id, evidence.id, "I confirm the reading.",
                             result["validation_id"])
        again = validate_evidence(db, evidence.id, worker.id, preserve_review=False)
    assert again["validation_status"] == "requires_supervisor_review"
    assert task_report(db, worker.id, assignment.id).requires_supervisor_review
    with pytest.raises(HTTPException):
        update_progress(db, worker.id, assignment.id, item.id, "complete")
    with pytest.raises(HTTPException):
        submit_task(db, worker.id, assignment.id)
    with pytest.raises(HTTPException):
        prepare_evidence_reprocessing(db, evidence)


def test_confirmation_invalidated_when_extraction_changes(lifecycle):
    db, worker, assignment, _, _ = lifecycle
    evidence = add_evidence(lifecycle, "document")
    with patch("app.graph.validation.check_evidence_completeness", return_value=COMPLETE):
        result = validate_evidence(db, evidence.id, worker.id)
        record_clarification(db, worker.id, assignment.id, evidence.id, "Confirmed", result["validation_id"])
        evidence.extracted_information = {"observation": "different"}
        db.commit()
        assert validate_evidence(db, evidence.id, worker.id)["validation_status"] != "accepted"


@pytest.mark.parametrize("modality", QUALITY)
def test_reprocessing_cannot_erase_review(lifecycle, modality, tmp_path):
    db, worker, assignment, _, _ = lifecycle
    evidence = add_evidence(lifecycle, modality, confidence=0.9, information={
        "extracted_fields": [{"field": "voltage", "value": 12, "unit": "V"}]
    })
    with patch("app.graph.validation.check_evidence_completeness", return_value=COMPLETE):
        assert validate_evidence(db, evidence.id, worker.id)["requires_supervisor_review"]
    path = tmp_path / "sample"
    path.write_bytes(b"original")
    evidence.storage_path = str(path)
    db.commit()
    functions = {"image": process_image_evidence, "audio": process_voice_evidence,
                 "document": process_document_evidence}
    module = {"image": "image_evidence_integration", "audio": "voice_evidence",
              "document": "document_evidence_integration"}[modality]
    kwargs = {"expected_component": "Panel"} if modality == "image" else {}
    with patch(f"app.services.{module}.EVIDENCE_DIR", tmp_path), pytest.raises(HTTPException):
        functions[modality](db, evidence.id, worker.id, **kwargs)
    db.refresh(evidence)
    assert evidence.processing_status == "processed"
    assert evidence.extracted_information["extracted_fields"][0]["value"] == 12
    assert task_report(db, worker.id, assignment.id).requires_supervisor_review


def test_gemini_failure_blocks_validation_and_submission(lifecycle):
    db, worker, assignment, _, item = lifecycle
    evidence = add_evidence(lifecycle, "document", confidence=0.95)
    with patch("app.services.gemini.get_gemini_client", side_effect=TimeoutError), \
         patch("app.services.gemini_reliability.time.sleep"):
        result = validate_evidence(db, evidence.id, worker.id)
    assert result["validation_status"] != "accepted"
    assert result["completeness_result"]["assessment_status"] == "unavailable"
    with pytest.raises(HTTPException):
        update_progress(db, worker.id, assignment.id, item.id, "complete")
    with pytest.raises(HTTPException):
        submit_task(db, worker.id, assignment.id)
