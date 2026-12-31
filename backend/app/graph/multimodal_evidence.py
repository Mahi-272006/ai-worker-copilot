
from typing import TypedDict
from uuid import UUID

from sqlalchemy.orm import Session
from langgraph.graph import StateGraph, START, END

from app.services.evidence import retrieve_evidence
from app.services.evidence_processing import run_processing
from app.services.evidence_storage import EVIDENCE_DIR
from app.services.voice_evidence import process_voice_evidence
from app.services.image_evidence_integration import process_image_evidence
from app.services.document_evidence_integration import process_document_evidence


class MultimodalEvidenceState(TypedDict, total=False):
    evidence_id: UUID
    worker_id: UUID
    expected_component: str
    task_context: str
    recover_abandoned: bool
    evidence_type: str
    result: dict


def build_multimodal_evidence_graph(db: Session):

    def process_evidence_node(state: MultimodalEvidenceState):
        try:
            return _process_evidence_node(state)
        except Exception:
            db.rollback()
            raise

    def _process_evidence_node(state: MultimodalEvidenceState):

        evidence = retrieve_evidence(
            db=db,
            evidence_id=state["evidence_id"],
            worker_id=state["worker_id"],
        )
        evidence_type = evidence.evidence_type
        recover = state.get("recover_abandoned", False)

        if evidence_type == "audio":

            result = process_voice_evidence(
                db=db,
                evidence_id=state["evidence_id"],
                worker_id=state["worker_id"],
                recover_abandoned=recover,
            )

        elif evidence_type == "image":

            expected_component = state.get("expected_component")

            result = process_image_evidence(
                db=db,
                evidence_id=state["evidence_id"],
                worker_id=state["worker_id"],
                expected_component=expected_component,
                task_context=state.get("task_context", ""),
                recover_abandoned=recover,
            )

        elif evidence_type == "document":

            result = process_document_evidence(
                db=db,
                evidence_id=state["evidence_id"],
                worker_id=state["worker_id"],
                task_context=state.get("task_context", ""),
                recover_abandoned=recover,
            )

        else:
            result = run_processing(db, state["evidence_id"], state["worker_id"], EVIDENCE_DIR,
                                    lambda _: {"processing_status": "failed", "quality_flags": {
                                        "processing_error": "Unsupported evidence type."}},
                                    recover_abandoned=recover)

        return {
            "evidence_type": evidence_type,
            "result": result,
        }

    graph = StateGraph(MultimodalEvidenceState)

    graph.add_node("process_evidence", process_evidence_node)

    graph.add_edge(START, "process_evidence")
    graph.add_edge("process_evidence", END)

    return graph.compile()
