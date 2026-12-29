from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.assignments import AssignmentRepository
from app.repositories.workers import WorkerRepository


def check_task_eligibility(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
) -> dict:

    worker_repository = WorkerRepository(db)
    assignment_repository = AssignmentRepository(db)

    worker = worker_repository.get_by_id(worker_id)

    if worker is None:
        return {
            "eligible": False,
            "reason": "Worker does not exist.",
        }

    assignment = assignment_repository.get_worker_assignment(
        worker_id=worker_id,
        assignment_id=assignment_id,
    )

    if assignment is None:
        return {
            "eligible": False,
            "reason": "This task is not assigned to this worker.",
        }

    instances = sorted(
        assignment.instances,
        key=lambda item: item.created_at,
        reverse=True,
    )

    if not instances:
        return {
            "eligible": False,
            "reason": "No task instance exists for this assignment.",
        }

    status = instances[0].status

    if status in ("submitted", "completed"):
        return {
            "eligible": False,
            "reason": f"The task is already {status}.",
        }

    return {
        "eligible": True,
        "reason": "The task is assigned to this worker and can be continued.",
        "task_status": status,
    }