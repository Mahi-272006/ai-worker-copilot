from datetime import datetime, timezone
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.main import app
from app.db.base import Base
from app.models import Worker, TaskTemplate, TaskAssignment, TaskInstance, ChecklistItem, TaskChecklistProgress
from app.services.work import task_view, checklist_view


def test_health():
    assert TestClient(app).get("/api/health").json() == {"status": "ok"}


def test_version_pinned_and_instance_progress():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    family = uuid4()
    with Session(engine) as db:
        worker = Worker(employee_id="W1", name="Demo Worker", role="Technician", region="North")
        first = TaskTemplate(family_id=family, version=1, title="Inspection")
        item = ChecklistItem(position=0, title="Inspect label", instructions="Read label")
        first.items.append(item)
        assignment = TaskAssignment(worker=worker, template=first, assigned_at=now, due_at=now,
                                    location="Site A", priority="High")
        instance = TaskInstance(assignment=assignment)
        instance.progress.append(TaskChecklistProgress(item=item, status="complete"))
        db.add_all([instance, TaskTemplate(family_id=family, version=2, title="Updated inspection")])
        db.commit()
        assert task_view(instance).template_version == 1
        assert checklist_view(instance)[0].status == "complete"
    engine.dispose()
