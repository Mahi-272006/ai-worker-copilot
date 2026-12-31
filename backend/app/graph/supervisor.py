import logging
from typing import TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session
from pydantic import ValidationError

from app.agents.multimodal_evidence import MultimodalEvidenceAgent
from app.agents.task_understanding import TaskUnderstandingAgent
from app.agents.worker_guidance import WorkerGuidanceAgent
from app.repositories.workers import WorkerRepository
from app.schemas.supervisor import RouteDecision, Specialist, SupervisorIntent
from app.services.gemini import propose_supervisor_route
from app.services.gemini_reliability import GeminiOutputError, GeminiRequestError
from app.services.validation import validate_evidence
from app.services.evidence import retrieve_evidence
from app.services.supervisor_safety import guidance_evidence_gate, needs_human_review
from app.services.task_workflow import task_report
from app.tools.task_details import get_task_details

logger = logging.getLogger(__name__)
MAX_STEPS = 16

ALLOWED_STARTS = {
    SupervisorIntent.TASK: {Specialist.TASK},
    SupervisorIntent.GUIDANCE: {Specialist.TASK, Specialist.GUIDANCE},
    SupervisorIntent.EVIDENCE: {Specialist.EVIDENCE, Specialist.VALIDATION},
}
ALLOWED_NEXT = {
    Specialist.TASK: {Specialist.GUIDANCE},
    Specialist.GUIDANCE: set(),
    Specialist.EVIDENCE: {Specialist.VALIDATION},
    Specialist.VALIDATION: set(),
}


class SupervisorState(TypedDict, total=False):
    worker_id: UUID
    assignment_id: UUID | None
    evidence_id: UUID | None
    user_message: str
    intent: SupervisorIntent
    decision: RouteDecision
    selected_agent: Specialist | None
    agents_used: list[Specialist]
    agent_results: dict[str, dict]
    task: dict
    matched_task_title: str
    evidence: dict
    validation_status: str | None
    requires_clarification: bool
    requires_supervisor_review: bool
    error: str | None
    routing_failure_category: str
    final_response: str
    next_agent: Specialist | None


def build_supervisor_graph(db: Session):
    def stop(message: str, *, review: bool = False) -> dict:
        return {
            "requires_clarification": not review,
            "requires_supervisor_review": review,
            "final_response": message,
            "next_agent": None,
        }

    def context_node(state: SupervisorState) -> dict:
        if not WorkerRepository(db).get_by_id(state["worker_id"]):
            return stop("Worker not found. Please check your worker details.")
        assignment_id = state.get("assignment_id")
        if assignment_id:
            task = get_task_details(db, state["worker_id"], assignment_id)
            if not task:
                return stop("This assignment could not be found for your worker account.")
            return {"task": task}
        return {}

    def understand_node(state: SupervisorState) -> dict:
        try:
            decision = propose_supervisor_route(
                state["user_message"], bool(state.get("assignment_id")),
                bool(state.get("evidence_id")), state.get("task"),
            )
            return {"decision": decision, "intent": decision.intent}
        except Exception as exc:
            status_code = None
            model = None

            if isinstance(exc, GeminiRequestError):
                category = exc.category
                status_code = exc.status_code
                model = exc.model
            elif isinstance(exc, (GeminiOutputError, ValidationError)):
                category = "invalid_response"
            elif isinstance(exc, TimeoutError):
                category = "timeout"
            else:
                category = "unexpected"

            logger.warning(
        "Supervisor routing failed stage=understand "
        "category=%s exception_type=%s status_code=%s model=%s "
        "assignment_supplied=%s task_context_retrieved=%s",
        category,
        type(exc).__name__,
        status_code,
        model,
        bool(state.get("assignment_id")),
        bool(state.get("task")),
    )

            return {
        "error": "routing_unavailable",
        "routing_failure_category": category,
        **stop(
            "I couldn't understand the request safely. "
            "Please describe the task or evidence you need help with."
        ),
    }

    def route_node(state: SupervisorState) -> dict:
        decision = state["decision"]
        agent = decision.selected_agent
        if decision.intent == SupervisorIntent.REPORT:
            if decision.requires_clarification or agent is not None or not state.get("assignment_id"):
                return stop("Please provide the assignment ID to view task progress.")
            return {}
        if (decision.requires_clarification or agent is None
                or agent not in ALLOWED_STARTS.get(decision.intent, set())):
            return stop("Please tell me which task or evidence you need help with.")
        if agent == Specialist.GUIDANCE and not state.get("assignment_id"):
            agent = Specialist.TASK
        if decision.intent == SupervisorIntent.EVIDENCE:
            if not state.get("evidence_id"):
                return stop("Please provide the ID of the uploaded evidence.")
            evidence = retrieve_evidence(db, state["evidence_id"], state["worker_id"])
            if state.get("assignment_id") and evidence.assignment_id != state["assignment_id"]:
                return stop("This evidence does not belong to the selected assignment.")
            task = get_task_details(db, state["worker_id"], evidence.assignment_id)
            if not task:
                return stop("The assignment for this evidence could not be found.")
            if task["status"] in {"submitted", "completed"}:
                return stop("This task is closed. Please contact your supervisor.", review=True)
            item = next((i for i in task["checklist"] if i["id"] == evidence.checklist_item_id), None)
            if evidence.checklist_item_id and not item:
                return stop("The evidence checklist item could not be found.")
            if evidence.evidence_type == "image" and not item:
                return stop("Please link the image to a checklist item first.")
            if evidence.processing_status == "pending":
                agent = Specialist.EVIDENCE
            elif evidence.processing_status == "processing":
                return stop("This evidence is still being processed. Please check again later.")
            elif evidence.processing_status == "processed":
                agent = Specialist.VALIDATION
            else:
                return stop("Evidence could not be processed. Please check the upload or contact your supervisor.")
            return {"next_agent": agent, "task": task, "evidence": {
                "assignment_id": evidence.assignment_id,
                "item": item,
            }}
        return {"next_agent": agent}

    def report_node(state: SupervisorState) -> dict:
        report = task_report(db, state["worker_id"], state["assignment_id"])
        details = " ".join(b.message for b in report.blockers)
        return {
            "requires_supervisor_review": report.requires_supervisor_review,
            "requires_clarification": False,
            "final_response": (
                f"{report.title}: {report.completed_items} of {report.total_items} checklist items complete. "
                f"Task status: {report.status}. {details}"
            ).strip(),
            "agent_results": {"task_report": {
                "status": report.status, "can_submit": report.can_submit,
                "blockers": [b.model_dump(mode="json") for b in report.blockers],
                "next_item_id": str(report.next_item_id) if report.next_item_id else None,
            }},
        }

    def specialist_node(state: SupervisorState) -> dict:
        agent = state["next_agent"]
        used = state.get("agents_used", [])
        if agent is None or agent in used or len(used) >= len(Specialist):
            return {"error": "routing_loop", **stop("I couldn't safely continue. Please contact your supervisor.", review=True)}
        results = dict(state.get("agent_results", {}))
        update: dict = {"agents_used": [*used, agent], "selected_agent": agent, "next_agent": None}
        try:
            if agent == Specialist.TASK:
                result = TaskUnderstandingAgent(db).understand(
                    state["worker_id"], state["user_message"], state.get("assignment_id")
                ).model_dump(mode="json")
                task = result.get("task")
                results[agent.value] = {"status": result["status"]}
                if task:
                    results[agent.value].update({
                        "assignment_id": task["assignment_id"], "title": task["title"],
                    })
                elif result.get("candidates"):
                    results[agent.value]["candidates"] = [
                        {"assignment_id": c["assignment_id"], "title": c["title"]}
                        for c in result["candidates"]
                    ]
                if result["status"] != "matched" or not task:
                    update.update(stop(result["message"]))
                elif state.get("assignment_id") and str(state["assignment_id"]) != task["assignment_id"]:
                    update.update(stop("The identified task differs from the selected assignment. Please clarify which task you mean."))
                elif state["intent"] == SupervisorIntent.GUIDANCE:
                    update["assignment_id"] = UUID(task["assignment_id"])
                    update["matched_task_title"] = task["title"]
                    update["next_agent"] = Specialist.GUIDANCE
                else:
                    update["final_response"] = f"I found your assigned task: {task['title']}."
            elif agent == Specialist.GUIDANCE:
                if not state.get("assignment_id"):
                    raise ValueError("Assignment required")
                gate = guidance_evidence_gate(db, state["worker_id"], state["assignment_id"])
                if gate:
                    update.update(stop(
                        "Please resolve the outstanding evidence with your supervisor before continuing.",
                        review=gate == "review",
                    ))
                    results[agent.value] = {"status": "evidence_gate_blocked"}
                    update["agents_used"] = used
                    update["agent_results"] = results
                    return update
                result = WorkerGuidanceAgent(db).guide(
                    state["worker_id"], state["assignment_id"], state["user_message"]
                )
                results[agent.value] = {"status": result["status"]}
                if result.get("step"):
                    results[agent.value]["step_title"] = result["step"].get("step_title")
                message = result["message"]
                if state.get("matched_task_title") and result["status"] == "guidance_ready":
                    message = f"{state['matched_task_title']}. {message}"
                update["final_response"] = message
                if result["status"] not in {"guidance_ready", "task_finished", "all_steps_complete"}:
                    update["requires_clarification"] = True
            elif agent == Specialist.EVIDENCE:
                if not state.get("evidence_id") or not state.get("evidence"):
                    raise ValueError("Evidence context required")
                task = state["task"]
                item = state["evidence"]["item"]
                context = f"Task: {task['title']}\nDescription: {task['description']}"
                if item:
                    context += f"\nChecklist item: {item['title']}\nInstructions: {item['instructions']}"
                result = MultimodalEvidenceAgent(db).process(
                    state["evidence_id"], state["worker_id"],
                    item["title"] if item else None, context,
                )
                status = result.get("status")
                results[agent.value] = {"status": status}
                if status == "processed" and result.get("processing_status") == "processed":
                    update["next_agent"] = Specialist.VALIDATION
                else:
                    update.update(stop("Evidence could not be processed. Please check the upload and try again."))
            elif agent == Specialist.VALIDATION:
                if not state.get("evidence_id") or not state.get("evidence"):
                    raise ValueError("Evidence context required")
                evidence = retrieve_evidence(db, state["evidence_id"], state["worker_id"])
                result = validate_evidence(
                    db, state["evidence_id"], state["worker_id"],
                    require_human_review=needs_human_review(evidence.extracted_information),
                    preserve_review=True,
                )
                status = result.get("validation_status")
                results[agent.value] = {"validation_status": status}
                update["validation_status"] = status
                if status == "requires_supervisor_review" or result.get("requires_supervisor_review"):
                    update.update(stop("This evidence requires supervisor review. Please contact your supervisor.", review=True))
                elif status == "accepted" and not result.get("requires_worker_confirmation"):
                    update["final_response"] = "The evidence was accepted by validation. This does not complete the task."
                elif status == "needs_clarification" or result.get("requires_worker_confirmation"):
                    update.update(stop("The evidence needs your clarification. Please confirm the information with your supervisor."))
                elif status in {"needs_more_evidence", "rejected"}:
                    update.update(stop("The evidence was not accepted. Please provide the required evidence or contact your supervisor."))
                else:
                    update.update(stop("Validation is pending. Please contact your supervisor before proceeding.", review=True))
            else:
                raise ValueError("Unregistered agent")
        except Exception:
            db.rollback()
            logger.exception("Supervisor specialist failed")
            update.update({"error": "specialist_failed", **stop(
                "I couldn't complete this request safely. Please try again or contact your supervisor.", review=True
            )})
        update["agent_results"] = results
        return update

    def transition_node(state: SupervisorState) -> dict:
        next_agent = state.get("next_agent")
        used = state.get("agents_used", [])
        if next_agent and (not used or next_agent not in ALLOWED_NEXT.get(used[-1], set())
                           or next_agent in used):
            return stop("I couldn't safely continue. Please contact your supervisor.", review=True)
        return {}

    def finish_node(state: SupervisorState) -> dict:
        return {"final_response": state.get("final_response") or "Please clarify your request."}

    graph = StateGraph(SupervisorState)
    graph.add_node("context", context_node)
    graph.add_node("understand", understand_node)
    graph.add_node("route", route_node)
    graph.add_node("specialist", specialist_node)
    graph.add_node("report", report_node)
    graph.add_node("transition", transition_node)
    graph.add_node("finish", finish_node)
    graph.add_edge(START, "context")
    graph.add_conditional_edges("context", lambda s: "finish" if s.get("final_response") else "understand")
    graph.add_conditional_edges("understand", lambda s: "finish" if s.get("error") else "route")
    graph.add_conditional_edges("route", lambda s: (
        "report" if s.get("intent") == SupervisorIntent.REPORT and not s.get("final_response")
        else "specialist" if s.get("next_agent") else "finish"
    ))
    graph.add_edge("report", "finish")
    graph.add_edge("specialist", "transition")
    graph.add_conditional_edges("transition", lambda s: "specialist" if s.get("next_agent") else "finish")
    graph.add_edge("finish", END)
    return graph.compile()
