import io
import statistics
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.evidence import router as evidence_router
from app.api.supervisor import router as supervisor_router
from app.api.task_workflow import router as workflow_router
from app.db.base import Base
from app.db.session import get_db
from app.models import Worker, TaskTemplate, ChecklistItem, TaskAssignment, TaskInstance
from app.schemas.supervisor import RouteDecision, Specialist, SupervisorIntent


@pytest.fixture
def workflow(tmp_path, request):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as db:
        now = datetime.now(timezone.utc)
        worker = Worker(employee_id="phase8", name="Test Worker", role="Technician", region="North")
        template = TaskTemplate(version=1, title="Distribution transformer inspection",
                                description="Inspect the distribution transformer.")
        item = ChecklistItem(position=0, title="Record visible condition",
                             instructions="Record visible condition.", requires_evidence=getattr(request, "param", True))
        template.items = [item]
        assignment = TaskAssignment(worker=worker, template=template, assigned_at=now,
                                    due_at=now + timedelta(days=1), location="Site", priority="High")
        instance = TaskInstance(assignment=assignment)
        db.add(instance)
        db.flush()
        ids = str(worker.id), str(assignment.id), str(instance.id), str(item.id)

    app = FastAPI()
    for router in (evidence_router, supervisor_router, workflow_router):
        app.include_router(router, prefix="/api")

    def session_override():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = session_override
    directory = tmp_path / "evidence"
    with patch("app.services.evidence_storage.EVIDENCE_DIR", directory), \
         patch("app.services.image_evidence_integration.EVIDENCE_DIR", directory), \
         patch("app.services.voice_evidence.EVIDENCE_DIR", directory), \
         patch("app.services.document_evidence_integration.EVIDENCE_DIR", directory):
        with TestClient(app) as client:
            yield client, ids, directory
    engine.dispose()


@pytest.mark.parametrize("modality", ["image", "audio", "document"])
def test_upload_process_validate_and_report(workflow, modality):
    client, (worker, assignment, instance, item), directory = workflow
    if modality == "image":
        stream = io.BytesIO()
        Image.new("RGB", (640, 640), (120, 120, 120)).save(stream, format="PNG")
        content, filename, mime = stream.getvalue(), "inspection.png", "image/png"
    elif modality == "audio":
        content = (Path(__file__).resolve().parents[1] / "test_audio.m4a").read_bytes()
        filename, mime = "inspection.m4a", "audio/mp4"
    else:
        content, filename, mime = b"Inspection record: visible condition noted.", "inspection.txt", "text/plain"

    completeness = {"assessment_status": "completed", "is_complete": True, "missing_information": [],
                    "uncertain_information": [], "conflicting_information": [], "reason": "Complete"}
    with patch("app.services.image_evidence.extract_visual_observations", return_value={
        "status": "success", "image_suitability": "suitable", "component_match": "match",
        "visible_observations": ["Panel visible"], "uncertainties": [],
    }), patch("app.services.voice_evidence.transcribe_audio", return_value={
        "status": "success", "transcript": "Panel visible", "language": "en",
        "segments": [{"text": "Panel visible", "avg_logprob": -0.1}],
    }), patch("app.services.voice_evidence.extract_voice_information", return_value={
        "status": "success", "measurements": [], "equipment_ids": [], "safety_instructions": [],
        "other_observations": ["Panel visible"], "uncertainty_notes": [],
    }), patch("app.services.document_evidence.extract_fields", return_value={
        "status": "success", "fields": [{"name": "condition", "value": "visible", "confidence": "high"}],
        "uncertainties": [],
    }), patch("app.graph.validation.check_evidence_completeness", return_value=completeness):
        uploaded = client.post("/api/evidence/upload", data={
            "worker_id": worker, "assignment_id": assignment, "task_instance_id": instance,
            "checklist_item_id": item, "evidence_type": modality,
        }, files={"file": (filename, content, mime)})
        assert uploaded.status_code == 200, uploaded.text
        evidence_id = uploaded.json()["evidence_id"]
        processed = client.post(f"/api/evidence/{evidence_id}/process", data={"worker_id": worker})
        assert processed.status_code == 200, processed.text
        assert processed.json()["processing_status"] == "processed"
        validated = client.post(f"/api/evidence/{evidence_id}/validate", data={"worker_id": worker})
        assert validated.status_code == 200, validated.text
        assert validated.json()["validation_status"] != "accepted"

    report = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": worker}).json()
    assert report["status"] == "in_progress"
    assert report["evidence"][0]["evidence_id"] == evidence_id
    assert report["evidence"][0]["requires_worker_confirmation"] or report["requires_supervisor_review"]
    assert next(directory.iterdir()).read_bytes() == content
    assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": worker}).status_code == 409


def test_supervisor_task_and_guidance(workflow):
    client, (worker, assignment, _, _), _ = workflow
    with patch("app.graph.supervisor.propose_supervisor_route", return_value=RouteDecision(
        intent=SupervisorIntent.GUIDANCE, selected_agent=Specialist.TASK, requires_clarification=False,
    )), patch("app.services.worker_guidance.generate_worker_response", return_value="Record visible condition."):
        response = client.post("/api/supervisor/chat", json={
            "worker_id": worker, "user_message": "How do I inspect the distribution transformer?",
        })
    assert response.status_code == 200
    assert response.json()["agents_used"] == ["task_understanding", "worker_guidance"]
    assert "Record visible condition" in response.json()["final_response"]


@pytest.mark.parametrize("workflow", [False], indirect=True)
def test_submission_for_configured_optional_evidence(workflow):
    client, (worker, assignment, _, item), _ = workflow
    progress = client.post(f"/api/tasks/{assignment}/checklist/{item}/progress",
                           json={"worker_id": worker, "status": "complete"})
    assert progress.status_code == 200
    submitted = client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": worker})
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "submitted"
    assert submitted.json()["completed_at"] is None
    assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": worker}).status_code == 409
    report = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": worker}).json()
    assert report["requires_supervisor_review"]


def test_local_report_latency(workflow):
    client, (worker, assignment, _, _), _ = workflow
    durations = []
    for _ in range(10):
        start = time.perf_counter()
        response = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": worker})
        durations.append((time.perf_counter() - start) * 1000)
        assert response.status_code == 200
    print(f"SQLite in-process report requests: n={len(durations)}, "
          f"median_ms={statistics.median(durations):.2f}, max_ms={max(durations):.2f}")


def test_storage_failure_leaves_no_evidence_record(workflow):
    client, (worker, assignment, instance, item), _ = workflow
    with patch("app.services.evidence.save_evidence_file", side_effect=OSError("storage unavailable")):
        response = client.post("/api/evidence/upload", data={
            "worker_id": worker, "assignment_id": assignment, "task_instance_id": instance,
            "checklist_item_id": item, "evidence_type": "document",
        }, files={"file": ("record.txt", b"Inspection", "text/plain")})
    assert response.status_code == 503
    report = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": worker}).json()
    assert report["evidence"] == []
    assert report["status"] == "pending"


@pytest.mark.parametrize("modality", ["image", "audio", "document"])
def test_required_evidence_confirmation_lifecycle(workflow, modality):
    client, (worker, assignment, instance, item), _ = workflow
    if modality == "image":
        stream = io.BytesIO()
        Image.effect_noise((640, 640), 50).save(stream, format="PNG")
        content, filename, mime = stream.getvalue(), "panel.png", "image/png"
    elif modality == "audio":
        content, filename, mime = b"test audio", "panel.m4a", "audio/mp4"
    else:
        content, filename, mime = b"Panel visible.", "panel.txt", "text/plain"
    complete = {"assessment_status": "completed", "is_complete": True, "reason": "Complete",
                "missing_information": [], "uncertain_information": [], "conflicting_information": []}
    with patch("app.services.image_evidence.extract_visual_observations", return_value={
        "status": "success", "image_suitability": "suitable", "component_match": "match",
        "visible_observations": ["Panel visible"], "uncertainties": [],
    }), patch("app.services.voice_evidence.check_audio_quality", return_value={
        "status": "success", "usable": True, "warnings": [],
    }), patch("app.services.voice_evidence.transcribe_audio", return_value={
        "status": "success", "transcript": "Panel visible", "language": "en",
        "segments": [{"text": "Panel visible", "avg_logprob": -0.1}],
    }), patch("app.services.voice_evidence.extract_voice_information", return_value={
        "status": "success", "measurements": [], "equipment_ids": [], "safety_instructions": [],
        "other_observations": ["Panel visible"], "uncertainty_notes": [],
    }), patch("app.services.document_evidence.extract_fields", return_value={
        "status": "success", "extracted_fields": [{"field": "condition", "value": "visible"}],
        "uncertainties": [], "warnings": [],
    }), patch("app.graph.validation.check_evidence_completeness", return_value=complete):
        uploaded = client.post("/api/evidence/upload", data={
            "worker_id": worker, "assignment_id": assignment, "task_instance_id": instance,
            "checklist_item_id": item, "evidence_type": modality,
        }, files={"file": (filename, content, mime)})
        assert uploaded.status_code == 200, uploaded.text
        evidence_id = uploaded.json()["evidence_id"]
        processed = client.post(f"/api/evidence/{evidence_id}/process", data={"worker_id": worker})
        assert processed.json()["processing_status"] == "processed", processed.text
        validation = client.post(f"/api/evidence/{evidence_id}/validate", data={"worker_id": worker})
        assert validation.json()["validation_status"] == "needs_clarification", validation.text
        progress_url = f"/api/tasks/{assignment}/checklist/{item}/progress"
        assert client.post(progress_url, json={"worker_id": worker, "status": "complete"}).status_code == 409
        confirmation = client.post(f"/api/tasks/{assignment}/evidence/{evidence_id}/clarifications", json={
            "worker_id": worker, "message": "I confirm the displayed extraction.",
            "confirmed_validation_id": validation.json()["validation_id"],
        })
        assert confirmation.status_code == 200, confirmation.text
        again = client.post(f"/api/evidence/{evidence_id}/validate", data={"worker_id": worker})
        assert again.json()["validation_status"] == "accepted", again.text
        assert client.post(progress_url, json={"worker_id": worker, "status": "complete"}).status_code == 200
        submitted = client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": worker})
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["status"] == "submitted"
