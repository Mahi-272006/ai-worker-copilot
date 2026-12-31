"""In-process workflow tests. Gemini and speech outputs are synthetic fixtures."""
import io
import json
import shutil
from pathlib import Path
from unittest.mock import Mock, patch

import pymupdf
import pytest
from PIL import Image, ImageFilter

from test_phase8_workflows import workflow
from app.services.document_evidence import analyze_uploaded_document
from app.tools.assess_transcription_confidence import assess_transcription_confidence
from app.tools.validate_consistency import validate_consistency
from app.tools.check_audio_quality import check_audio_quality
from app.tools.template_matching import match_task_template
from app.tools.assess_evidence_confidence import assess_technical_quality
from app.tools.check_image_quality import check_image_quality


COMPLETE = {"is_complete": True, "provided_information": ["condition"], "missing_information": [],
            "uncertain_information": [], "conflicting_information": [], "reason": "Complete",
            "suggested_question": None}
ROUTE = {"intent": "evidence", "selected_agent": "validation", "requires_clarification": False}


def response(payload):
    return Mock(text=json.dumps(payload, ensure_ascii=False))


@pytest.mark.parametrize("modality", ["image", "audio", "document"])
def test_supervisor_to_submission_with_mocked_ai(workflow, modality):
    client, (worker, assignment, instance, item), directory = workflow
    if modality == "image":
        stream = io.BytesIO()
        Image.effect_noise((640, 640), 50).save(stream, format="PNG")
        content, filename, mime = stream.getvalue(), "panel.png", "image/png"
        outputs = [{"image_suitability": "suitable", "component_match": "match",
                    "photo_issues": [], "visible_observations": ["Panel visible"],
                    "visible_text": [], "uncertainties": [], "retake_instructions": ""}]
    elif modality == "audio":
        content, filename, mime = b"synthetic audio fixture", "panel.m4a", "audio/mp4"
        outputs = [{"measurements": [], "equipment_ids": [], "safety_instructions": [],
                    "other_observations": ["Panel visible"], "uncertainty_notes": []}]
    else:
        with pymupdf.open() as pdf:
            pdf.new_page()
            content = pdf.tobytes()
        filename, mime = "scanned.pdf", "application/pdf"
        outputs = [
            {"pages": [{"page_number": 1, "extracted_text": "Panel visible",
                        "uncertain_text": [], "readability": "good"}]},
            {"document_summary": "Panel condition", "document_type": "inspection",
             "extracted_fields": [{"field": "condition", "value": "visible", "unit": None,
                                    "source_page": 1, "source_text": "Panel visible",
                                    "confidence": "high", "uncertain": False}],
             "missing_fields": [], "uncertainties": [], "warnings": []},
        ]
    sdk = Mock()
    replies = iter([ROUTE, *outputs, COMPLETE])
    sdk.models.generate_content.side_effect = lambda **kwargs: response(next(replies, COMPLETE))
    with patch("app.services.gemini.get_gemini_client", return_value=sdk), \
         patch("app.services.voice_evidence.check_audio_quality",
               return_value={"status": "success", "usable": True, "warnings": []}), \
         patch("app.services.voice_evidence.transcribe_audio", return_value={
             "status": "success", "transcript": "Panel theek dikhta hai", "language": "hi",
             "segments": [{"text": "Panel theek dikhta hai", "avg_logprob": -0.1}],
         }):
        upload = client.post("/api/evidence/upload", data={
            "worker_id": worker, "assignment_id": assignment, "task_instance_id": instance,
            "checklist_item_id": item, "evidence_type": modality,
        }, files={"file": (filename, content, mime)})
        assert upload.status_code == 200, upload.text
        evidence = upload.json()["evidence_id"]
        chat = client.post("/api/supervisor/chat", json={
            "worker_id": worker, "assignment_id": assignment, "evidence_id": evidence,
            "user_message": "Check this evidence",
        })
        assert chat.status_code == 200, chat.text
        result = chat.json()
        assert result["agents_used"] == ["multimodal_evidence", "validation"], result
        assert result["validation_status"] == "needs_clarification"
        assert client.post(f"/api/evidence/{evidence}/process", data={"worker_id": worker}).status_code == 409
        validation = client.post(f"/api/evidence/{evidence}/validate", data={"worker_id": worker})
        assert validation.status_code == 200, validation.text
        confirmation = client.post(f"/api/tasks/{assignment}/evidence/{evidence}/clarifications", json={
            "worker_id": worker, "message": "I confirm the displayed extraction.",
            "confirmed_validation_id": validation.json()["validation_id"],
        })
        assert confirmation.status_code == 200, confirmation.text
        validated = client.post(f"/api/evidence/{evidence}/validate", data={"worker_id": worker})
        assert validated.json()["validation_status"] == "accepted", validated.text
        progress = client.post(f"/api/tasks/{assignment}/checklist/{item}/progress",
                               json={"worker_id": worker, "status": "complete"})
        assert progress.status_code == 200, progress.text
        submitted = client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": worker})
        assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"
        assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": worker}).status_code == 409
        assert client.post(f"/api/evidence/{evidence}/process", data={"worker_id": worker}).status_code == 409
        report = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": worker}).json()
        assert report["status"] == "submitted" and report["completed_items"] == 1
        assert report["evidence"][0]["validation_status"] == "accepted"
        assert next(directory.iterdir()).read_bytes() == content


@pytest.mark.parametrize("modality,filename,mime", [
    ("image", "broken.png", "image/png"),
    ("audio", "broken.wav", "audio/wav"),
    ("document", "broken.pdf", "application/pdf"),
])
def test_corrupt_media_never_advances_to_validation(workflow, modality, filename, mime):
    client, (worker, assignment, instance, item), _ = workflow
    uploaded = client.post("/api/evidence/upload", data={
        "worker_id": worker, "assignment_id": assignment, "task_instance_id": instance,
        "checklist_item_id": item, "evidence_type": modality,
    }, files={"file": (filename, b"corrupt fixture", mime)})
    assert uploaded.status_code == 200
    evidence = uploaded.json()["evidence_id"]
    with patch("app.graph.supervisor.propose_supervisor_route") as route:
        from app.schemas.supervisor import RouteDecision
        route.return_value = RouteDecision.model_validate(ROUTE)
        result = client.post("/api/supervisor/chat", json={
            "worker_id": worker, "assignment_id": assignment, "evidence_id": evidence,
            "user_message": "Check this evidence",
        }).json()
    assert result["agents_used"] == ["multimodal_evidence"]
    assert client.post(f"/api/evidence/{evidence}/validate", data={"worker_id": worker}).status_code == 409
    assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": worker}).status_code == 409


def test_unsupported_format_and_duplicate_uploads(workflow):
    client, (worker, assignment, instance, item), _ = workflow
    data = {"worker_id": worker, "assignment_id": assignment, "task_instance_id": instance,
            "checklist_item_id": item, "evidence_type": "image"}
    assert client.post("/api/evidence/upload", data=data,
                       files={"file": ("bad.bmp", b"data", "image/bmp")}).status_code == 400
    upload = client.post("/api/evidence/upload", data=data,
                         files={"file": ("panel.png", b"same bytes", "image/png")})
    assert upload.status_code == 200
    duplicate = client.post("/api/evidence/upload", data=data,
                            files={"file": ("panel.png", b"same bytes", "image/png")})
    assert duplicate.status_code == 409
    report = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": worker}).json()
    assert [e["evidence_id"] for e in report["evidence"]] == [upload.json()["evidence_id"]]
    assert not report["can_submit"]


@pytest.mark.parametrize("transcript,segments", [
    ("Panel theek dikhta hai", []),
    ("Reading 12 V", [{"text": "Reading 12 V", "avg_logprob": -1.8}]),
    ("Voltage baarah volts", [{"text": "Voltage baarah volts"}]),
    ("Voltage baarah volts", [{"text": "Voltage baarah volts", "avg_logprob": -0.1}]),
    ("वोल्टेज बारह है", [{"text": "वोल्टेज बारह है", "avg_logprob": -0.1}]),
    ("Panel visible", [{"text": "Panel", "avg_logprob": -0.1}, {"text": "visible"}]),
])
def test_uncertain_synthetic_transcripts_require_confirmation(transcript, segments):
    result = assess_transcription_confidence({
        "status": "success", "transcript": transcript, "language": "hi", "segments": segments,
    })
    assert result["requires_worker_confirmation"]
    assert result["assessment"] != "no_obvious_issues"


def test_incomplete_scanned_document_fails(tmp_path):
    path = tmp_path / "scan.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.new_page()
        pdf.save(path)
    with patch("app.services.document_evidence.ocr_document_pages", return_value={
        "status": "success", "pages": [{"page_number": 1, "extracted_text": "Page one"}],
        "warnings": [],
    }), patch("app.services.document_evidence.extract_fields") as extract:
        result = analyze_uploaded_document(str(path))
    assert result["status"] == "failed"
    extract.assert_not_called()


def test_contradictory_structured_measurements_are_reported():
    current = {"id": "a", "extracted_information": {"measurements": [{"value": 12, "unit": "V"}]}}
    other = {"id": "b", "extracted_information": {"measurements": [{"value": 14, "unit": "V"}]}}
    assert validate_consistency(current, [other])["issues"][0]["other_evidence_id"] == "b"


def test_guidance_uses_assigned_checklist_and_report_is_read_only(workflow):
    client, (worker, assignment, _, _), _ = workflow
    sdk = Mock()
    sdk.models.generate_content.side_effect = [
        response({"intent": "guidance", "selected_agent": "task_understanding",
                  "requires_clarification": False}),
        Mock(text="Record visible condition."),
        response({"intent": "report", "selected_agent": None, "requires_clarification": False}),
    ]
    with patch("app.services.gemini.get_gemini_client", return_value=sdk):
        guidance = client.post("/api/supervisor/chat", json={
            "worker_id": worker, "assignment_id": assignment,
            "user_message": "How do I inspect the distribution transformer?",
        }).json()
        assert guidance["agents_used"] == ["task_understanding", "worker_guidance"]
        assert "Record visible condition" in guidance["final_response"]
        before = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": worker}).json()
        report = client.post("/api/supervisor/chat", json={
            "worker_id": worker, "assignment_id": assignment, "user_message": "Show my progress",
        }).json()
        after = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": worker}).json()
    assert report["agent_results"]["task_report"]["status"] == before["status"]
    assert before == after


def test_identical_task_candidates_are_ambiguous():
    tasks = [{"title": "Transformer inspection", "description": "Inspect transformer", "assignment_id": str(i)}
             for i in range(2)]
    result = match_task_template("Transformer inspection", tasks)
    assert result["status"] == "ambiguous"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required for audio quality analysis")
def test_existing_noisy_audio_quality_is_preserved():
    path = Path(__file__).resolve().parents[1] / "transformer voltage noisy.wav"
    quality = check_audio_quality(str(path))
    assert quality["status"] == "success"
    assert "warnings" in quality and "usable" in quality
    if quality["warnings"] or not quality["usable"]:
        assert assess_technical_quality({"audio_quality": quality,
                                         "transcription_assessment": "no_obvious_issues"}) != "usable"


def test_missing_document_fields_remain_blocked():
    assert assess_technical_quality({"ocr_status": "success", "extraction_status": "success",
                                     "missing_fields": ["required condition"]}) == "warning"


def test_blurry_image_warnings_block_validation(workflow):
    client, (worker, assignment, instance, item), _ = workflow
    image = Image.effect_noise((640, 640), 50).filter(ImageFilter.GaussianBlur(40))
    quality = check_image_quality(image)
    assert quality["warnings"]
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    with patch("app.services.image_evidence.extract_visual_observations", return_value={
        "status": "success", "image_suitability": "suitable", "component_match": "match",
        "visible_observations": ["Panel visible"], "uncertainties": [],
    }), patch("app.graph.validation.check_evidence_completeness", return_value={
        "assessment_status": "completed", "is_complete": True, "reason": "Complete",
        "missing_information": [], "uncertain_information": [], "conflicting_information": [],
    }):
        upload = client.post("/api/evidence/upload", data={
            "worker_id": worker, "assignment_id": assignment, "task_instance_id": instance,
            "checklist_item_id": item, "evidence_type": "image",
        }, files={"file": ("blur.png", stream.getvalue(), "image/png")})
        evidence = upload.json()["evidence_id"]
        assert client.post(f"/api/evidence/{evidence}/process", data={"worker_id": worker}).status_code == 200
        validation = client.post(f"/api/evidence/{evidence}/validate", data={"worker_id": worker}).json()
        assert validation["validation_status"] != "accepted"
        assert any(issue["field"] == "quality_flags" for issue in validation["issues"])


def test_failed_transcription_stops_supervisor_transition(workflow):
    client, (worker, assignment, instance, item), _ = workflow
    upload = client.post("/api/evidence/upload", data={
        "worker_id": worker, "assignment_id": assignment, "task_instance_id": instance,
        "checklist_item_id": item, "evidence_type": "audio",
    }, files={"file": ("record.wav", b"audio fixture", "audio/wav")})
    evidence = upload.json()["evidence_id"]
    with patch("app.graph.supervisor.propose_supervisor_route") as route, \
         patch("app.services.voice_evidence.check_audio_quality",
               return_value={"status": "success", "usable": True, "warnings": []}), \
         patch("app.services.voice_evidence.transcribe_audio",
               return_value={"status": "failed", "transcript": None}):
        from app.schemas.supervisor import RouteDecision
        route.return_value = RouteDecision.model_validate(ROUTE)
        chat = client.post("/api/supervisor/chat", json={
            "worker_id": worker, "assignment_id": assignment, "evidence_id": evidence,
            "user_message": "Process the recording",
        }).json()
    assert chat["agents_used"] == ["multimodal_evidence"]
    record = client.get(f"/api/evidence/{evidence}", params={"worker_id": worker}).json()
    assert record["processing_status"] == "failed"
    assert record["extracted_information"]["confirmation"]["requires_worker_confirmation"]
