
from typing import TypedDict
from uuid import UUID

from sqlalchemy.orm import Session
from langgraph.graph import StateGraph, START, END

from app.services.evidence import retrieve_evidence
from app.services.voice_evidence import process_voice_evidence
from app.services.image_evidence_integration import process_image_evidence
from app.services.document_evidence_integration import process_document_evidence


class MultimodalEvidenceState(TypedDict, total=False):
    evidence_id: UUID
    worker_id: UUID
    expected_component: str
    task_context: str
    evidence_type: str
    result: dict


def build_multimodal_evidence_graph(db: Session):

    def process_evidence_node(state: MultimodalEvidenceState):

        evidence = retrieve_evidence(
            db=db,
            evidence_id=state["evidence_id"],
            worker_id=state["worker_id"],
        )

        evidence_type = evidence.evidence_type

        if evidence_type == "audio":

            result = process_voice_evidence(
                db=db,
                evidence_id=state["evidence_id"],
                worker_id=state["worker_id"],
            )

        elif evidence_type == "image":

            expected_component = state.get("expected_component")

            if not expected_component:
                return {
                    "evidence_type": evidence_type,
                    "result": {
                        "status": "failed",
                        "error": "Expected component is required for image evidence.",
                    },
                }

            result = process_image_evidence(
                db=db,
                evidence_id=state["evidence_id"],
                worker_id=state["worker_id"],
                expected_component=expected_component,
                task_context=state.get("task_context", ""),
            )

        elif evidence_type == "document":

            result = process_document_evidence(
                db=db,
                evidence_id=state["evidence_id"],
                worker_id=state["worker_id"],
                task_context=state.get("task_context", ""),
            )

        else:
            result = {
                "status": "failed",
                "error": "Unsupported evidence type.",
            }

        return {
            "evidence_type": evidence_type,
            "result": result,
        }

    graph = StateGraph(MultimodalEvidenceState)

    graph.add_node("process_evidence", process_evidence_node)

    graph.add_edge(START, "process_evidence")
    graph.add_edge("process_evidence", END)

    return graph.compile()
