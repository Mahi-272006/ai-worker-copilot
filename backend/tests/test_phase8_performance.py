"""Bounded reliability and local resource regression checks."""
import io
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from google.genai import errors
from PIL import Image
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from uuid import uuid4

from app.schemas.supervisor import RouteDecision
from app.services.gemini_reliability import GeminiOutputError, GeminiRequestError, request_content
from app.services.evidence_storage import save_evidence_file, delete_evidence_file, MAX_FILE_SIZE
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Worker
from test_phase8_workflows import workflow


@pytest.mark.parametrize("workers", [5, 10, 25])
def test_mock_ai_load_is_bounded(workers):
    def run(case):
        class Client:
            def __init__(self):
                self.models = self
                self.calls = 0

            def generate_content(self, **kwargs):
                self.calls += 1
                if case == "slow":
                    time.sleep(0.02)
                if case == "timeout":
                    raise httpx.ReadTimeout("fixture")
                if case == "rate_limit":
                    raise errors.APIError(429, {"error": {"message": "fixture"}},
                                          response=httpx.Response(429))
                if case == "recover" and self.calls == 1:
                    raise httpx.ConnectError("fixture")
                if case == "invalid":
                    return SimpleNamespace(text='{"intent":"invented"}')
                return SimpleNamespace(text='{"intent":"task","selected_agent":"task_understanding",'
                                            '"requires_clarification":false}')

        client = Client()
        try:
            request_content(lambda: client, model="fixture", contents="", config=None,
                            output_schema=RouteDecision)
            outcome = "success"
        except (GeminiRequestError, ValueError, GeminiOutputError):
            outcome = "blocked"
        return case, client.calls, outcome

    cases = ["slow", "timeout", "rate_limit", "recover", "invalid"]
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run, cases * workers))
    for case, calls, outcome in results:
        assert calls == {"slow": 1, "timeout": 3, "rate_limit": 3, "recover": 2, "invalid": 1}[case]
        assert outcome == ("blocked" if case in {"timeout", "rate_limit", "invalid"} else "success")
    print(f"Mock AI: workers={workers}, calls={sum(r[1] for r in results)}, "
          f"blocked={sum(r[2] == 'blocked' for r in results)}, elapsed_ms={(time.perf_counter()-start)*1000:.1f}")


@pytest.mark.parametrize("modality", ["image", "audio", "document"])
def test_local_multimodal_processing_timing(workflow, modality):
    client, (worker, assignment, instance, item), directory = workflow
    if modality == "image":
        buffer = io.BytesIO()
        Image.effect_noise((1600, 1200), 50).save(buffer, format="PNG")
        content, filename, mime = buffer.getvalue(), "sample.png", "image/png"
    elif modality == "audio":
        from pathlib import Path
        content = (Path(__file__).resolve().parents[1] / "test_audio.m4a").read_bytes()
        filename, mime = "sample.m4a", "audio/mp4"
    else:
        content, filename, mime = b"Inspection record: panel visible.", "sample.txt", "text/plain"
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
        "status": "success", "extracted_fields": [{"field": "condition", "value": "visible"}],
        "uncertainties": [], "warnings": [],
    }):
        start = time.perf_counter()
        uploaded = client.post("/api/evidence/upload", data={"worker_id": worker,
            "assignment_id": assignment, "task_instance_id": instance, "checklist_item_id": item,
            "evidence_type": modality}, files={"file": (filename, content, mime)})
        assert uploaded.status_code == 200
        evidence_id = uploaded.json()["evidence_id"]
        upload_ms = (time.perf_counter() - start) * 1000
        start = time.perf_counter()
        processed = client.post(f"/api/evidence/{evidence_id}/process", data={"worker_id": worker})
        process_ms = (time.perf_counter() - start) * 1000
        assert processed.status_code == 200 and processed.json()["processing_status"] == "processed"
    assert next(directory.iterdir()).read_bytes() == content
    assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": worker}).status_code == 409
    print(f"Media: {modality}, bytes={len(content)}, upload_ms={upload_ms:.1f}, "
          f"process_ms={process_ms:.1f}, AI mocked")


def test_bounded_storage_load_and_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.evidence_storage.EVIDENCE_DIR", tmp_path)

    def save(size):
        file = UploadFile(io.BytesIO(b"x" * size), filename="sample.png",
                          headers=Headers({"content-type": "image/png"}))
        return save_evidence_file(file, "image")

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=5) as pool:
        saved = list(pool.map(save, [2 * 1024 * 1024] * 5))
    assert len(list(tmp_path.iterdir())) == 5
    for record in saved:
        delete_evidence_file(record["storage_path"])
    with pytest.raises(HTTPException) as exc:
        save(MAX_FILE_SIZE + 1)
    assert exc.value.status_code == 413 and not list(tmp_path.iterdir())
    print(f"Storage: 5 concurrent 2 MiB files, oversize rejected, cleanup complete, "
          f"elapsed_ms={(time.perf_counter()-start)*1000:.1f}")


def test_database_unavailability_returns_503_and_recovers():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    worker_id = uuid4()
    with Session(engine) as db:
        db.add(Worker(id=worker_id, employee_id="fixture", name="Fixture", role="Test", region="Test"))
        db.commit()
    attempts = 0

    def dependency():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OperationalError(None, None, Exception("fixture connection failure"))
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = dependency
    try:
        with TestClient(app) as client:
            assert client.get(f"/api/workers/{worker_id}/tasks").status_code == 503
            assert client.get(f"/api/workers/{worker_id}/tasks").status_code == 200
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
