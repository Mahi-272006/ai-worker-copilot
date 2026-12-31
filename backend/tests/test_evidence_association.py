from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.evidence import router
from app.api.task_workflow import router as workflow_router
from app.db.base import Base
from app.db.session import get_db
from app.models import Worker, TaskTemplate, ChecklistItem, TaskAssignment, TaskInstance, Evidence


@pytest.fixture
def upload_context(tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as db:
        now = datetime.now(timezone.utc)
        worker = Worker(employee_id="association-test", name="Worker", role="Technician", region="North")
        ids = []
        for title in ("Selected", "Other"):
            template = TaskTemplate(version=1, title=title, items=[
                ChecklistItem(position=0, title="Record", instructions="Record the result.")
            ])
            assignment = TaskAssignment(worker=worker, template=template, assigned_at=now,
                                        due_at=now + timedelta(days=1), location="Office", priority="Medium")
            instance = TaskInstance(assignment=assignment)
            db.add(instance)
            db.flush()
            ids.append((assignment.id, instance.id, template.items[0].id))
        worker_id = worker.id
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.include_router(workflow_router, prefix="/api")

    def get_test_db():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    directory = tmp_path / "evidence"
    with patch("app.services.evidence_storage.EVIDENCE_DIR", directory), TestClient(app) as client:
        yield client, sessions, directory, worker_id, ids
    engine.dispose()


@pytest.mark.parametrize("modality,filename,mime", [
    ("image", "photo.png", "image/png"),
    ("document", "record.pdf", "application/pdf"),
    ("audio", "record.wav", "audio/wav"),
])
@pytest.mark.parametrize("association", ["missing", "invalid", "unknown", "other_assignment"])
def test_invalid_associations_are_rejected_before_storage(upload_context, modality, filename, mime, association):
    client, sessions, directory, worker, ids = upload_context
    assignment, instance, _ = ids[0]
    data = {"worker_id": str(worker), "assignment_id": str(assignment),
            "task_instance_id": str(instance), "evidence_type": modality}
    if association != "missing":
        data["checklist_item_id"] = {
            "invalid": "not-a-uuid", "unknown": str(uuid4()), "other_assignment": str(ids[1][2]),
        }[association]
    with patch("app.services.evidence.save_evidence_file") as save:
        response = client.post("/api/evidence/upload", data=data, files={"file": (filename, b"content", mime)})
        assert response.status_code in (404, 422)
        save.assert_not_called()
    assert not directory.exists()
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(Evidence)) == 0


@pytest.mark.parametrize("modality,filename,mime", [
    ("image", "photo.png", "image/png"),
    ("document", "record.pdf", "application/pdf"),
    ("audio", "record.wav", "audio/wav"),
])
def test_valid_association_persists(upload_context, modality, filename, mime):
    client, sessions, directory, worker, ids = upload_context
    assignment, instance, item = ids[0]
    response = client.post("/api/evidence/upload", data={
        "worker_id": str(worker), "assignment_id": str(assignment), "task_instance_id": str(instance),
        "checklist_item_id": str(item), "evidence_type": modality,
    }, files={"file": (filename, b"content", mime)})
    assert response.status_code == 200
    with sessions() as db:
        record = db.get(Evidence, UUID(response.json()["evidence_id"]))
        assert (record.assignment_id, record.task_instance_id, record.checklist_item_id) == (assignment, instance, item)
    assert len(list(directory.iterdir())) == 1


def test_historical_unlinked_evidence_is_preserved_and_blocks_submission(upload_context):
    client, sessions, directory, worker, ids = upload_context
    assignment, instance, item = ids[0]
    with sessions.begin() as db:
        old = Evidence(worker_id=worker, assignment_id=assignment, task_instance_id=instance,
                       checklist_item_id=None, evidence_type="document", original_filename="old.txt",
                       storage_path="historical.txt", mime_type="text/plain", file_size=4,
                       processing_status="processed")
        db.add(old)
        db.flush()
        old_id = old.id
    response = client.post("/api/evidence/upload", data={
        "worker_id": str(worker), "assignment_id": str(assignment), "task_instance_id": str(instance),
        "evidence_type": "document",
    }, files={"file": ("new.txt", b"new", "text/plain")})
    assert response.status_code == 422
    report = client.get(f"/api/tasks/{assignment}/report", params={"worker_id": str(worker)}).json()
    assert "unlinked_evidence" in [b["code"] for b in report["blockers"]]
    assert client.post(f"/api/tasks/{assignment}/submit", json={"worker_id": str(worker)}).status_code == 409
    with sessions() as db:
        old = db.get(Evidence, old_id)
        assert old.checklist_item_id is None and old.storage_path == "historical.txt"
        assert db.scalar(select(func.count()).select_from(Evidence)) == 1
    assert not directory.exists()
