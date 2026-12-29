
from uuid import UUID

from sqlalchemy.orm import Session

from app.graph.worker_guidance import build_worker_guidance_graph


class WorkerGuidanceAgent:

    def __init__(self, db: Session):
        self.graph = build_worker_guidance_graph(db)

    def guide(
        self,
        worker_id: UUID,
        assignment_id: UUID,
        user_message: str,
    ) -> dict:

        result = self.graph.invoke({
            "worker_id": worker_id,
            "assignment_id": assignment_id,
            "user_message": user_message,
        })

        return result["result"]
