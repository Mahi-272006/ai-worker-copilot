import json
import logging
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.graph.supervisor import build_supervisor_graph
from app.models import Worker, TaskTemplate, ChecklistItem, TaskAssignment, TaskInstance, TaskChecklistProgress
from app.schemas.supervisor import RouteDecision, Specialist, SupervisorIntent
from app.services.gemini import generate_worker_response, propose_supervisor_route
from app.services.gemini_reliability import GeminiRequestError
from app.services.task_understanding import understand_task
from app.tools.task_details import get_task_details, task_prompt_context


@pytest.fixture
def assignments():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        now = datetime.now(timezone.utc)
        worker = Worker(employee_id="context-test", name="Worker", role="Technician", region="North")
        other = Worker(employee_id="other", name="Other", role="Technician", region="North")
        selected = None
        for title in ("Area inspection", "Equipment inventory"):
            template = TaskTemplate(version=1, title=title, description=f"Scheduled {title}")
            template.items = [
                ChecklistItem(position=0, title="Review", instructions="Review the approved plan."),
                ChecklistItem(position=1, title="Record", instructions="Record approved observations."),
            ]
            assignment = TaskAssignment(worker=worker, template=template, assigned_at=now,
                                        due_at=now + timedelta(days=1), location="Site", priority="High")
            instance = TaskInstance(assignment=assignment, status="in_progress")
            instance.progress = [TaskChecklistProgress(item_id=template.items[0].id, status="complete")] if template.items[0].id else []
            db.add(instance)
            db.flush()
            if not instance.progress:
                instance.progress.append(TaskChecklistProgress(item_id=template.items[0].id, status="complete"))
            if selected is None:
                selected = assignment
        db.add(other)
        db.commit()
        yield db, worker.id, selected.id, other.id
    engine.dispose()


def state(worker, assignment, message="What should I do next?"):
    return {"worker_id": worker, "assignment_id": assignment, "user_message": message,
            "agents_used": [], "agent_results": {}}


def test_verified_context_reaches_router_and_prompt(assignments):
    db, worker, assignment, _ = assignments
    task = get_task_details(db, worker, assignment)
    response = '{"intent":"guidance","selected_agent":"worker_guidance","requires_clarification":false}'
    with patch("app.services.gemini.generate_gemini_content") as generate:
        generate.return_value.text = response
        propose_supervisor_route("Explain this step", True, False, task)
    contents = generate.call_args.kwargs["contents"]
    context = json.loads(contents.split("Verified selected task: ")[1].split("\nWorker message:")[0])
    assert context["assignment_id"] == str(assignment)
    assert context["title"] == "Area inspection"
    assert context["description"] == "Scheduled Area inspection"
    assert context["status"] == "in_progress"
    assert [i["status"] for i in context["checklist"]] == ["complete", "pending"]
    assert context["checklist"][1]["instructions"] == "Record approved observations."
    assert context["next_item_id"] == context["checklist"][1]["id"]
    with patch("app.graph.supervisor.propose_supervisor_route", return_value=RouteDecision(
        intent=SupervisorIntent.GUIDANCE, selected_agent=Specialist.GUIDANCE, requires_clarification=False
    )) as route, patch("app.graph.supervisor.WorkerGuidanceAgent") as guide:
        guide.return_value.guide.return_value = {"status": "guidance_ready", "message": "Approved."}
        result = build_supervisor_graph(db).invoke(state(worker, assignment))
    assert route.call_args.args[3] == task
    assert result["agents_used"] == [Specialist.GUIDANCE]


def test_selected_assignment_never_rematches_and_rejects_mismatch(assignments):
    db, worker, assignment, other = assignments
    with patch("app.services.task_understanding.get_assigned_tasks") as discover, \
         patch("app.services.task_understanding.match_task_template") as match:
        result = understand_task(db, worker, "Equipment inventory", assignment)
        assert result.status == "matched" and result.task.assignment_id == assignment
        assert understand_task(db, other, "Next?", assignment).status == "ineligible"
        assert understand_task(db, worker, "Next?", uuid4()).status == "ineligible"
        discover.assert_not_called()
        match.assert_not_called()
    with patch("app.graph.supervisor.propose_supervisor_route") as route:
        for invalid in (state(other, assignment), state(worker, uuid4())):
            result = build_supervisor_graph(db).invoke(invalid)
            assert result["requires_clarification"] and not result["agents_used"]
        route.assert_not_called()


@pytest.mark.parametrize("message", ["What should I do next?", "How do I prepare the work area?",
                                    "What safety checks are required?", "What should I record?",
                                    "Can you explain this step?"])
def test_guidance_uses_current_step_and_verified_context(assignments, message):
    db, worker, assignment, _ = assignments
    decision = RouteDecision(intent=SupervisorIntent.GUIDANCE, selected_agent=Specialist.GUIDANCE,
                             requires_clarification=False)
    with patch("app.graph.supervisor.propose_supervisor_route", return_value=decision), \
         patch("app.services.worker_guidance.generate_worker_response", return_value="Approved.") as generate:
        result = build_supervisor_graph(db).invoke(state(worker, assignment, message))
    assert result["agents_used"] == [Specialist.GUIDANCE]
    guidance = generate.call_args.kwargs["guidance"]
    assert guidance["step"]["step_title"] == "Record"
    assert guidance["task_context"] == task_prompt_context(get_task_details(db, worker, assignment))
    with patch("app.services.gemini.generate_gemini_content") as generate:
        generate.return_value.text = "Approved."
        generate_worker_response(message, guidance)
    prompt = generate.call_args.kwargs["contents"]
    assert "Scheduled Area inspection" in prompt and "Record approved observations." in prompt
    assert "approved site procedure" in prompt and "electrical isolation" in prompt


@pytest.mark.parametrize("failure,category", [(GeminiRequestError("timeout"), "timeout"),
                                               (ValueError("private content"), "unexpected")])
def test_routing_failure_is_distinct_and_logs_no_content(assignments, caplog, failure, category):
    db, worker, assignment, _ = assignments
    with caplog.at_level(logging.WARNING), patch("app.graph.supervisor.propose_supervisor_route", side_effect=failure):
        result = build_supervisor_graph(db).invoke(state(worker, assignment, "private worker message"))
    assert result["error"] == "routing_unavailable" and result["routing_failure_category"] == category
    assert "task_context_retrieved=True" in caplog.text and "assignment_supplied=True" in caplog.text
    assert "private" not in caplog.text and not result["agents_used"]


def test_invalid_structured_response_is_diagnosed(assignments, caplog):
    db, worker, assignment, _ = assignments
    with caplog.at_level(logging.WARNING), patch("app.services.gemini.generate_gemini_content") as generate:
        generate.return_value.text = '{"intent":"guidance"}'
        result = build_supervisor_graph(db).invoke(state(worker, assignment))
    assert result["routing_failure_category"] == "invalid_response"
    assert "exception_type=ValidationError" in caplog.text


def test_missing_assignment_context_and_review_gate(assignments):
    db, worker, assignment, _ = assignments
    decision = RouteDecision(intent=SupervisorIntent.GUIDANCE, selected_agent=Specialist.GUIDANCE,
                             requires_clarification=False)
    with patch("app.graph.supervisor.get_task_details", return_value=None), \
         patch("app.graph.supervisor.propose_supervisor_route") as route:
        result = build_supervisor_graph(db).invoke(state(worker, assignment))
        assert result["requires_clarification"]
        route.assert_not_called()
    with patch("app.graph.supervisor.propose_supervisor_route", return_value=decision), \
         patch("app.graph.supervisor.guidance_evidence_gate", return_value="review"), \
         patch("app.graph.supervisor.WorkerGuidanceAgent") as guide:
        result = build_supervisor_graph(db).invoke(state(worker, assignment))
        assert result["requires_supervisor_review"]
        guide.assert_not_called()
