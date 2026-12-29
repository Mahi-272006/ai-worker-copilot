
from uuid import UUID

from sqlalchemy.orm import Session

from app.tools.checklist_guidance import get_task_checklist


def get_step_instructions(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
    item_id: UUID,
) -> dict:

    task = get_task_checklist(
        db=db,
        worker_id=worker_id,
        assignment_id=assignment_id,
    )

    if task is None:
        return {
            "status": "not_found",
            "message": "The assigned task could not be found.",
        }

    if task["task_status"] in ("submitted", "completed"):
        return {
            "status": "task_finished",
            "message": "This task has already been submitted or completed.",
        }

    for item in task["checklist"]:

        if item["id"] == item_id:

            return {
                "status": "instructions_found",
                "task_title": task["task_title"],
                "step_id": item["id"],
                "step_position": item["position"],
                "step_title": item["title"],
                "instructions": item["instructions"],
                "step_status": item["status"],
            }

    return {
        "status": "step_not_found",
        "message": "This checklist item does not belong to the assigned task.",
    }
