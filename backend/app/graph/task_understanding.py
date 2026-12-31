from typing import TypedDict
from uuid import UUID

from sqlalchemy.orm import Session
from langgraph.graph import StateGraph, START, END

from app.services.task_understanding import understand_task


class TaskUnderstandingState(TypedDict, total=False):
    worker_id: UUID
    user_message: str
    assignment_id: UUID | None
    result: dict


def build_task_understanding_graph(db: Session):

    def understand_node(state: TaskUnderstandingState):
        response = understand_task(
            db=db,
            worker_id=state["worker_id"],
            user_message=state["user_message"],
            assignment_id=state.get("assignment_id"),
        )

        return {
            "result": response.model_dump(mode="json")
        }

    graph = StateGraph(TaskUnderstandingState)

    graph.add_node("understand_task", understand_node)

    graph.add_edge(START, "understand_task")
    graph.add_edge("understand_task", END)

    return graph.compile()
