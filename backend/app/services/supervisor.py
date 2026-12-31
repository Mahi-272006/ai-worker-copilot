import logging

from sqlalchemy.orm import Session

from app.graph.supervisor import MAX_STEPS, build_supervisor_graph
from app.schemas.supervisor import (
    SupervisorChatRequest,
    SupervisorChatResponse,
    SupervisorIntent,
)

logger = logging.getLogger(__name__)


def supervisor_chat(db: Session, request: SupervisorChatRequest) -> SupervisorChatResponse:
    try:
        result = build_supervisor_graph(db).invoke(
            {
                **request.model_dump(),
                "intent": SupervisorIntent.UNKNOWN,
                "agents_used": [],
                "agent_results": {},
                "requires_clarification": False,
                "requires_supervisor_review": False,
            },
            config={"recursion_limit": MAX_STEPS},
        )
        return SupervisorChatResponse(
            final_response=result["final_response"],
            agents_used=result["agents_used"],
            intent=result["intent"],
            requires_clarification=result["requires_clarification"],
            requires_supervisor_review=result["requires_supervisor_review"],
            validation_status=result.get("validation_status"),
            agent_results=result["agent_results"],
        )
    except Exception:
        db.rollback()
        logger.exception("Supervisor orchestration failed")
        return SupervisorChatResponse(
            final_response="I couldn't safely process this request. Please check the task or evidence details, or contact your supervisor.",
            agents_used=[],
            intent=SupervisorIntent.UNKNOWN,
            requires_clarification=True,
            requires_supervisor_review=False,
        )
