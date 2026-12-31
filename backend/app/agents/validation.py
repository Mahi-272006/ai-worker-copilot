from app.graph.validation import build_validation_graph


class ValidationAgent:

    def __init__(self):
        self.graph = build_validation_graph()

    def validate(
        self,
        evidence: dict,
        checklist_item: dict | None = None,
        related_evidence: list[dict] | None = None,
        worker_clarifications: list[dict] | None = None,
    ) -> dict:

        result = self.graph.invoke({
            "evidence": evidence,
            "checklist_item": checklist_item,
            "related_evidence": related_evidence or [],
            "worker_clarifications": worker_clarifications or [],
            "checks_passed": [],
            "issues": [],
            "requires_worker_confirmation": False,
            "requires_supervisor_review": False,
        })

        return result["result"]
