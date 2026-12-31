from uuid import UUID

from sqlalchemy.orm import Session

from app.tools.assigned_tasks import get_assigned_tasks
from app.tools.task_details import get_task_details
from app.tools.template_matching import match_task_template
from app.tools.template_version import get_template_version
from app.tools.task_eligibility import check_task_eligibility

from app.schemas.task_context import TaskUnderstandingResponse


def understand_task(
    db: Session,
    worker_id: UUID,
    user_message: str,
    assignment_id: UUID | None = None,
) -> TaskUnderstandingResponse:
    # A selected assignment is already disambiguated. Verify ownership through
    # eligibility and retrieve that assignment without searching other tasks.
    if assignment_id is not None:
        eligibility = check_task_eligibility(db, worker_id, assignment_id)
        if not eligibility["eligible"]:
            return TaskUnderstandingResponse(status="ineligible", message=eligibility["reason"])
        details = get_task_details(db, worker_id, assignment_id)
        if details is None:
            return TaskUnderstandingResponse(status="not_found", message="The assigned task could not be retrieved.")
        return TaskUnderstandingResponse(
            status="matched", message=f"I found your assigned task: {details['title']}.", task=details,
        )

    assigned_tasks = get_assigned_tasks(db, worker_id)

    if not assigned_tasks:
        return TaskUnderstandingResponse(
            status="no_assignments",
            message="You currently have no assigned tasks.",
        )

    match_result = match_task_template(
        user_message,
        assigned_tasks,
    )

    if match_result["status"] == "needs_clarification":
        return TaskUnderstandingResponse(
            status="needs_clarification",
            message="Please tell me which task you want to work on.",
        )

    if match_result["status"] == "not_found":
        return TaskUnderstandingResponse(
            status="not_found",
            message="I couldn't identify a matching assigned task.",
        )

    if match_result["status"] == "ambiguous":
        return TaskUnderstandingResponse(
            status="ambiguous",
            message="I found multiple possible tasks. Which one do you mean?",
            candidates=match_result["matches"],
        )

    selected_task = match_result["matches"][0]

    eligibility = check_task_eligibility(
        db=db,
        worker_id=worker_id,
        assignment_id=selected_task["assignment_id"],
    )

    if not eligibility["eligible"]:
        return TaskUnderstandingResponse(
            status="ineligible",
            message=eligibility["reason"],
        )

    details = get_task_details(
        db=db,
        worker_id=worker_id,
        assignment_id=selected_task["assignment_id"],
    )

    if details is None:
        return TaskUnderstandingResponse(
            status="not_found",
            message="The assigned task could not be retrieved.",
        )

    # Retrieve the exact template version linked to the assignment.
    version_details = get_template_version(
        db,
        details["template_id"],
    )

    if version_details is None:
        return TaskUnderstandingResponse(
            status="not_found",
            message="The task template could not be retrieved.",
        )

    return TaskUnderstandingResponse(
        status="matched",
        message=(
            f"I found your assigned task: {details['title']}. "
            "You can continue working on it."
        ),
        task=details,
    )
