from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker

import app.seed as seed_module
from app.db.base import Base
from app.graph.supervisor import build_supervisor_graph
from app.models import (
    Worker, TaskTemplate, TaskAssignment, TaskInstance, ChecklistItem,
    TaskChecklistProgress, Notification, Evidence, EvidenceValidation,
)
from app.schemas.supervisor import RouteDecision, Specialist, SupervisorIntent
from app.services.task_workflow import worker_summary
from app.tools.task_details import get_task_details


@pytest.fixture
def sessions():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with patch.object(seed_module, "SessionLocal", factory):
        yield factory
    engine.dispose()


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_fresh_and_repeat_seed(sessions):
    seed_module.seed()
    seed_module.seed()
    with sessions() as db:
        assert [count(db, model) for model in (
            Worker, TaskTemplate, ChecklistItem, TaskAssignment, TaskInstance,
            TaskChecklistProgress, Notification,
        )] == [1, 2, 6, 2, 2, 6, 2]
        template = db.get(TaskTemplate, seed_module.seed_id("template"))
        assert template.version == 1
        assert [i.requires_evidence for i in template.items] == [False, False, False, True]
        instance = db.get(TaskInstance, seed_module.seed_id("instance"))
        assert all(p.status == "pending" for p in instance.progress)


def test_existing_worker_and_history_preserved(sessions):
    with sessions.begin() as db:
        worker = seed_module._create_initial_worker_and_task(db, datetime.now(timezone.utc))
        old_assignment = worker.assignments[0]
        old_instance = old_assignment.instances[0]
        old_instance.status = "in_progress"
        old_instance.progress[0].status = "complete"
        db.flush()
        evidence = Evidence(worker_id=worker.id, assignment_id=old_assignment.id, task_instance_id=old_instance.id,
                            checklist_item_id=old_assignment.template.items[0].id, evidence_type="document",
                            original_filename="record.txt", storage_path="record.txt", mime_type="text/plain",
                            file_size=4, processing_status="processed", extracted_information={"note": "record"})
        db.add(evidence)
        db.flush()
        db.add(EvidenceValidation(evidence_id=evidence.id, validation_status="accepted",
                                  checks_passed=[], issues=[], requires_worker_confirmation=False,
                                  requires_supervisor_review=False))
        worker_id = worker.id
    models = (Worker, TaskTemplate, ChecklistItem, TaskAssignment, TaskInstance,
              TaskChecklistProgress, Notification, Evidence, EvidenceValidation)
    with sessions() as db:
        before = {model: {r.id: dict(r._mapping) for r in db.execute(select(model.__table__))}
                  for model in models}
    seed_module.seed()
    seed_module.seed()
    with sessions() as db:
        for model in models:
            after = {r.id: dict(r._mapping) for r in db.execute(select(model.__table__))}
            assert all(after[key] == row for key, row in before[model].items())
        assert count(db, Worker) == 1
        assert count(db, TaskAssignment) == 2
        assert db.get(TaskAssignment, seed_module.seed_id("assignment")).worker_id == worker_id


def test_conflicting_definition_stops_without_overwriting(sessions):
    seed_module.seed()
    with sessions.begin() as db:
        db.get(TaskTemplate, seed_module.seed_id("template")).description = "Conflicting definition"
    with pytest.raises(ValueError, match="Inventory seed conflict"):
        seed_module.seed()
    with sessions() as db:
        assert db.get(TaskTemplate, seed_module.seed_id("template")).description == "Conflicting definition"


def test_selected_inventory_reaches_supervisor_and_guidance(sessions):
    seed_module.seed()
    with sessions() as db:
        worker = db.scalar(select(Worker).where(Worker.employee_id == "FT-3187"))
        assignment_id = seed_module.seed_id("assignment")
        tasks = worker_summary(db, worker.id).tasks
        assert any(t.assignment_id == assignment_id and t.title == seed_module.INVENTORY_TITLE for t in tasks)
        details = get_task_details(db, worker.id, assignment_id)
        assert details["description"] == seed_module.INVENTORY_DESCRIPTION
        assert len(details["checklist"]) == 4
        decision = RouteDecision(intent=SupervisorIntent.GUIDANCE, selected_agent=Specialist.GUIDANCE,
                                 requires_clarification=False)
        with patch("app.graph.supervisor.propose_supervisor_route", return_value=decision) as route, \
             patch("app.services.worker_guidance.generate_worker_response", return_value="Approved.") as generate:
            result = build_supervisor_graph(db).invoke({
                "worker_id": worker.id, "assignment_id": assignment_id,
                "user_message": "What should I do next?", "agents_used": [], "agent_results": {},
            })
        assert route.call_args.args[3]["assignment_id"] == assignment_id
        assert generate.call_args.kwargs["guidance"]["task_context"]["title"] == seed_module.INVENTORY_TITLE
        assert generate.call_args.kwargs["guidance"]["step"]["step_title"] == "Prepare the inventory record"
        assert result["agents_used"] == [Specialist.GUIDANCE]
