
from typing import TypedDict
from uuid import UUID

from sqlalchemy.orm import Session
from langgraph.graph import StateGraph, START, END

from app.services.worker_guidance import guide_worker


class WorkerGuidanceState(TypedDict, total=False):
    worker_id: UUID
    assignment_id: UUID
    user_message: str
    result: dict


def build_worker_guidance_graph(db: Session):

    def guidance_node(state: WorkerGuidanceState):

        response = guide_worker(
            db=db,
            worker_id=state["worker_id"],
            assignment_id=state["assignment_id"],
            user_message=state["user_message"],
        )

        return {"result": response}

    graph = StateGraph(WorkerGuidanceState)

    graph.add_node("worker_guidance", guidance_node)

    graph.add_edge(START, "worker_guidance")
    graph.add_edge("worker_guidance", END)

    return graph.compile()
