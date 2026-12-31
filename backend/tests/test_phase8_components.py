from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pymupdf
import pytest
from PIL import Image

from app.graph.validation import build_validation_graph
from app.services.document_evidence import analyze_uploaded_document
from app.services.image_evidence import analyze_uploaded_image
from app.tools.assess_transcription_confidence import assess_transcription_confidence
from app.tools.confirm_voice_information import confirm_voice_information
from app.tools.process_document import process_document
from app.tools.process_image import process_image
from app.services.validation import validate_evidence
from app.services.gemini import generate_worker_response, propose_supervisor_route
from pydantic import ValidationError


def test_image_processing_and_corrupt_input(tmp_path):
    image = tmp_path / "inspection.png"
    Image.new("RGB", (640, 640), (120, 120, 120)).save(image)
    original = image.read_bytes()
    with patch("app.services.image_evidence.extract_visual_observations", return_value={
        "status": "uncertain", "image_suitability": "uncertain", "uncertainties": ["Unclear"],
    }):
        result = analyze_uploaded_image(str(image), "panel")
    assert result["status"] == "uncertain"
    assert image.read_bytes() == original
    damaged = tmp_path / "damaged.jpg"
    damaged.write_bytes(b"not an image")
    assert process_image(str(damaged))["status"] == "failed"


def test_document_text_and_scanned_ocr(tmp_path):
    text_pdf = tmp_path / "text.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 50), "Inspection record with readable observations.")
        doc.save(text_pdf)
    assert process_document(str(text_pdf))["text_pages"] == 1
    scanned = tmp_path / "scanned.pdf"
    with pymupdf.open() as doc:
        doc.new_page()
        doc.save(scanned)
    with patch("app.services.document_evidence.ocr_document_pages", return_value={
        "status": "success", "pages": [{"page_number": 1, "extracted_text": "Inspection record"}],
        "warnings": [],
    }) as ocr, patch("app.services.document_evidence.extract_fields", return_value={
        "status": "uncertain", "fields": [], "uncertainties": ["Missing field"],
    }):
        result = analyze_uploaded_document(str(scanned))
    ocr.assert_called_once()
    assert result["status"] == "uncertain"
    assert result["pages"][0]["text"] == "Inspection record"


def test_voice_critical_and_missing_diagnostics_require_confirmation():
    for segments in ([], [{"text": "12 V", "avg_logprob": -1.5}]):
        result = assess_transcription_confidence({
            "status": "success", "transcript": "Reading 12 V", "language": "en", "segments": segments,
        })
        assert result["requires_worker_confirmation"]
        confirmation = confirm_voice_information(result, {"status": "success"}, {"status": "success", "usable": True})
        assert confirmation["requires_worker_confirmation"]


def test_validation_keeps_critical_review_and_missing_confidence():
    completeness = {
        "assessment_status": "completed", "is_complete": True, "missing_information": [],
        "uncertain_information": [], "conflicting_information": [], "reason": "Complete",
    }
    with patch("app.graph.validation.check_evidence_completeness", return_value=completeness):
        result = build_validation_graph().invoke({
            "evidence": {"extracted_information": {"observation": "live wire"}, "confidence": None},
            "checklist_item": {"instructions": "Record observations"},
            "related_evidence": [], "checks_passed": [], "issues": [],
            "requires_worker_confirmation": False, "requires_supervisor_review": False,
        })["result"]
    assert result["validation_status"] == "requires_supervisor_review"
    assert result["requires_worker_confirmation"]


@pytest.mark.parametrize("information, expected", [
    ({"measurements": [{"value": 12, "unit": "V"}]}, "requires_supervisor_review"),
    ({"visual_analysis": {"uncertainties": ["Unclear component"]}}, "requires_supervisor_review"),
    ({"confirmation": {"requires_worker_confirmation": True}}, "needs_clarification"),
])
def test_direct_validation_preserves_review_and_voice_confirmation(information, expected):
    evidence = SimpleNamespace(id=uuid4(), assignment_id=uuid4(), task_instance_id=uuid4(), checklist_item_id=None,
                               evidence_type="audio", extracted_information=information,
                               confidence=0.95, quality_flags=None, processing_status="processed",
                               superseded_at=None, replaces_evidence_id=None)
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = []
    db.query.return_value.filter.return_value.first.return_value = None
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
    with patch("app.services.validation.retrieve_evidence", return_value=evidence), \
         patch("app.services.validation.lock_evidence_task"), \
         patch("app.services.validation.get_task_details", return_value={"checklist": []}), \
         patch("app.services.validation.ValidationAgent") as agent:
        agent.return_value.validate.return_value = {
            "validation_status": "accepted", "checks_passed": [], "issues": [],
            "requires_worker_confirmation": False, "requires_supervisor_review": False,
        }
        result = validate_evidence(db, evidence.id, uuid4())
    assert result["validation_status"] == expected


def test_gemini_failure_and_invalid_route_fallbacks():
    guidance = {"status": "guidance_ready", "task_title": "Inspection", "step": {
        "step_title": "Record", "instructions": "Record the visible condition.", "step_status": "pending",
    }}
    with patch("app.services.gemini.get_gemini_client", side_effect=TimeoutError):
        assert "Record the visible condition." in generate_worker_response("Next step?", guidance)
    with patch("app.services.gemini.get_gemini_client") as client:
        client.return_value.models.generate_content.return_value.text = "not JSON"
        with pytest.raises(ValidationError):
            propose_supervisor_route("Next step?", True, False)
