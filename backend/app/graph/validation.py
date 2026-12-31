
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from app.tools.validate_requirements import validate_requirements
from app.tools.check_evidence_completeness import (
    check_evidence_completeness,
)
from app.tools.validate_measurements import validate_measurements
from app.tools.validate_consistency import validate_consistency
from app.tools.validate_safety import validate_safety
from app.tools.assess_evidence_confidence import (
    assess_evidence_confidence,
)


class ValidationState(TypedDict, total=False):
    evidence: dict
    checklist_item: dict | None
    related_evidence: list[dict]
    worker_clarifications: list[dict]

    checks_passed: list
    issues: list

    completeness_result: dict

    requires_worker_confirmation: bool
    requires_supervisor_review: bool

    validation_status: str
    result: dict


def build_validation_graph():

    def requirements_node(state: ValidationState):

        result = validate_requirements(
            state.get("evidence", {}).get("extracted_information"),
            state.get("checklist_item"),
        )

        return {
            "checks_passed": (
                state.get("checks_passed", [])
                + result["checks_passed"]
            ),
            "issues": (
                state.get("issues", [])
                + result["issues"]
            ),
        }

    def completeness_node(state: ValidationState):

        checklist_item = state.get("checklist_item")

        result = check_evidence_completeness(
            extracted_information=(
                state.get("evidence", {}).get(
                    "extracted_information"
                )
            ),
            checklist_item=checklist_item,
            worker_clarifications=state.get("worker_clarifications", []),
        )

        issues = []
        checks = []

        if result["assessment_status"] == "completed":

            if result["is_complete"]:
                checks.append(
                    "gemini_evidence_completeness_passed"
                )
            else:
                issues.append({
                    "field": "evidence_completeness",
                    "issue": result["reason"],
                    "severity": "high",
                    "missing_information": result[
                        "missing_information"
                    ],
                    "uncertain_information": result[
                        "uncertain_information"
                    ],
                    "conflicting_information": result[
                        "conflicting_information"
                    ],
                    "suggested_question": result[
                        "suggested_question"
                    ],
                })

        else:
            issues.append({
                "field": "evidence_completeness",
                "issue": result["reason"],
                "severity": "high",
            })

        # Only request worker clarification when an actual
        # completeness assessment identifies a problem.
        requires_confirmation = (
            result["assessment_status"] == "completed"
            and not result["is_complete"]
        )

        return {
            "completeness_result": result,
            "checks_passed": (
                state.get("checks_passed", []) + checks
            ),
            "issues": state.get("issues", []) + issues,
            "requires_worker_confirmation": (
                state.get("requires_worker_confirmation", False)
                or requires_confirmation
            ),
        }

    def measurement_node(state: ValidationState):

        result = validate_measurements(
            state.get("evidence", {}).get("extracted_information")
        )

        return {
            "checks_passed": (
                state.get("checks_passed", [])
                + result["checks_passed"]
            ),
            "issues": (
                state.get("issues", [])
                + result["issues"]
            ),
        }

    def consistency_node(state: ValidationState):

        result = validate_consistency(
            current_evidence=state["evidence"],
            related_evidence=state.get("related_evidence", []),
        )

        return {
            "checks_passed": (
                state.get("checks_passed", [])
                + result["checks_passed"]
            ),
            "issues": (
                state.get("issues", [])
                + result["issues"]
            ),
        }

    def safety_node(state: ValidationState):

        result = validate_safety(
            state.get("evidence", {}).get("extracted_information")
        )
        worker_safety = validate_safety({"worker_statements": [
            entry["message"] for entry in state.get("worker_clarifications", [])
        ]})
        result["issues"].extend(worker_safety["issues"])

        issues = result["issues"]

        critical_found = any(
            issue.get("severity") == "critical"
            for issue in issues
        )

        return {
            "checks_passed": (
                state.get("checks_passed", [])
                + result["checks_passed"]
            ),
            "issues": state.get("issues", []) + issues,
            "requires_supervisor_review": (
                state.get("requires_supervisor_review", False)
                or critical_found
            ),
        }

    def confidence_node(state: ValidationState):

        evidence = state.get("evidence", {})

        result = assess_evidence_confidence(
            confidence=evidence.get("confidence"),
            quality_flags=evidence.get("quality_flags"),
            worker_confirmed_unknown=evidence.get("worker_confirmed_unknown") is True,
        )

        return {
            "checks_passed": (
                state.get("checks_passed", [])
                + result["checks_passed"]
            ),
            "issues": (
                state.get("issues", [])
                + result["issues"]
            ),
            "requires_worker_confirmation": (
                state.get("requires_worker_confirmation", False)
                or result["requires_worker_confirmation"]
            ),
            "requires_supervisor_review": (
                state.get("requires_supervisor_review", False)
                or result["requires_supervisor_review"]
            ),
        }

    def decision_node(state: ValidationState):

        issues = state.get("issues", [])

        critical_found = any(
            issue.get("severity") == "critical"
            for issue in issues
        )

        high_found = any(
            issue.get("severity") == "high"
            for issue in issues
        )

        medium_found = any(
            issue.get("severity") == "medium"
            for issue in issues
        )

        completeness = state.get("completeness_result", {})

        if (
            state.get("requires_supervisor_review")
            or critical_found
        ):
            status = "requires_supervisor_review"

        elif state.get("requires_worker_confirmation"):
            status = "needs_clarification"

        elif high_found:
            status = "needs_more_evidence"

        elif medium_found:
            status = "needs_clarification"

        elif completeness.get("assessment_status") != "completed":
            status = "needs_more_evidence"

        elif not state.get("checklist_item"):
            status = "needs_more_evidence"

        else:
            status = "accepted"

        result = {
            "validation_status": status,
            "checks_passed": state.get("checks_passed", []),
            "issues": issues,
            "completeness_result": completeness,
            "requires_worker_confirmation": state.get(
                "requires_worker_confirmation", False
            ),
            "requires_supervisor_review": state.get(
                "requires_supervisor_review", False
            ),
        }

        return {
            "validation_status": status,
            "result": result,
        }

    graph = StateGraph(ValidationState)

    graph.add_node("requirements", requirements_node)
    graph.add_node("completeness", completeness_node)
    graph.add_node("measurements", measurement_node)
    graph.add_node("consistency", consistency_node)
    graph.add_node("safety", safety_node)
    graph.add_node("confidence", confidence_node)
    graph.add_node("decision", decision_node)

    graph.add_edge(START, "requirements")
    graph.add_edge("requirements", "completeness")
    graph.add_edge("completeness", "measurements")
    graph.add_edge("measurements", "consistency")
    graph.add_edge("consistency", "safety")
    graph.add_edge("safety", "confidence")
    graph.add_edge("confidence", "decision")
    graph.add_edge("decision", END)

    return graph.compile()
