
from uuid import UUID

from sqlalchemy.orm import Session

from app.graph.multimodal_evidence import (
    build_multimodal_evidence_graph,
)


class MultimodalEvidenceAgent:

    def __init__(self, db: Session):
        self.graph = build_multimodal_evidence_graph(db)

    def process(
        self,
        evidence_id: UUID,
        worker_id: UUID,
        expected_component: str | None = None,
        task_context: str = "",
        *, recover_abandoned: bool = False,
    ) -> dict:

        result = self.graph.invoke({
            "evidence_id": evidence_id,
            "worker_id": worker_id,
            "expected_component": expected_component,
            "task_context": task_context,
            "recover_abandoned": recover_abandoned,
        })

        return result["result"]
