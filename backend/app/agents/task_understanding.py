from uuid import UUID

from sqlalchemy.orm import Session

from app.graph.task_understanding import (
    build_task_understanding_graph,
)

from app.schemas.task_context import TaskUnderstandingResponse


class TaskUnderstandingAgent:

    def __init__(self, db: Session):
        self.graph = build_task_understanding_graph(db)

    def understand(
        self,
        worker_id: UUID,
        user_message: str,
        assignment_id: UUID | None = None,
    ) -> TaskUnderstandingResponse:

        result = self.graph.invoke({
            "worker_id": worker_id,
            "user_message": user_message,
            "assignment_id": assignment_id,
        })

        return TaskUnderstandingResponse.model_validate(
            result["result"]
        )
