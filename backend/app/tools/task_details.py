from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.assignments import AssignmentRepository


def task_prompt_context(task: dict) -> dict:
    """Project verified assignment data for routing and approved guidance."""
    items = sorted(task.get("checklist", []), key=lambda item: item["position"])
    next_item = next((item for item in items if item["status"] in ("pending", "attention")), None)
    return {
        "assignment_id": task["assignment_id"],
        "title": task["title"],
        "description": task["description"],
        "status": task["status"],
        "checklist": [
            {key: item[key] for key in ("id", "position", "title", "instructions", "status")}
            for item in items
        ],
        "next_item_id": next_item["id"] if next_item and task["status"] not in ("submitted", "completed") else None,
    }


def get_task_details(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
) -> dict | None:

    repository = AssignmentRepository(db)

    assignment = repository.get_worker_assignment(
        worker_id=worker_id,
        assignment_id=assignment_id,
    )

    if assignment is None:
        return None

    instances = sorted(
        assignment.instances,
        key=lambda item: item.created_at,
        reverse=True,
    )

    instance = instances[0] if instances else None

    progress_by_item = {}

    if instance:
        progress_by_item = {
            progress.item_id: progress.status
            for progress in instance.progress
        }

    checklist = []

    for item in assignment.template.items:
        checklist.append({
            "id": item.id,
            "position": item.position,
            "title": item.title,
            "instructions": item.instructions,
            "status": progress_by_item.get(item.id, "pending"),
        })

    return {
        "assignment_id": assignment.id,
        "instance_id": instance.id if instance else None,
        "template_id": assignment.template.id,
        "template_version": assignment.template.version,
        "title": assignment.template.title,
        "description": assignment.template.description,
        "location": assignment.location,
        "priority": assignment.priority,
        "status": instance.status if instance else "unavailable",
        "assigned_at": assignment.assigned_at,
        "due_at": assignment.due_at,
        "checklist": checklist,
    }
