
from uuid import UUID

from sqlalchemy.orm import Session

from app.tools.checklist_guidance import get_task_checklist


def get_next_step(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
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
            "next_step": None,
        }

    if task["task_status"] in ("submitted", "completed"):
        return {
            "status": "task_finished",
            "message": "This task has already been submitted or completed.",
            "next_step": None,
        }

    pending_items = [
        item
        for item in task["checklist"]
        if item["status"] in ("pending", "attention")
    ]

    if not pending_items:
        return {
            "status": "all_steps_complete",
            "message": "All checklist items are complete.",
            "next_step": None,
        }

    next_item = min(
        pending_items,
        key=lambda item: item["position"],
    )

    return {
        "status": "next_step_found",
        "message": "Here is your next checklist step.",
        "task_title": task["task_title"],
        "next_step": next_item,
    }
