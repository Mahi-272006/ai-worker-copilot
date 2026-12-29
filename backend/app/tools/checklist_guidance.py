
from uuid import UUID

from sqlalchemy.orm import Session

from app.tools.task_details import get_task_details


def get_task_checklist(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
) -> dict | None:
    """
    Retrieve the checklist for a task assigned to a worker.
    """

    task = get_task_details(
        db=db,
        worker_id=worker_id,
        assignment_id=assignment_id,
    )

    if task is None:
        return None

    return {
        "assignment_id": task["assignment_id"],
        "instance_id": task["instance_id"],
        "task_title": task["title"],
        "task_status": task["status"],
        "checklist": task["checklist"],
    }
