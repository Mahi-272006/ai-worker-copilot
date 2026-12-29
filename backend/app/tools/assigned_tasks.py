from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.assignments import AssignmentRepository


def get_assigned_tasks(db: Session, worker_id: UUID) -> list[dict]:
    repository = AssignmentRepository(db)
    assignments = repository.get_worker_assignments(worker_id)

    results = []

    for assignment in assignments:
        instances = sorted(
            assignment.instances,
            key=lambda item: item.created_at,
            reverse=True,
        )

        instance = instances[0] if instances else None
        template = assignment.template

        results.append({
            "assignment_id": assignment.id,
            "instance_id": instance.id if instance else None,
            "template_id": template.id,
            "template_version": template.version,
            "title": template.title,
            "description": template.description,
            "location": assignment.location,
            "priority": assignment.priority,
            "status": instance.status if instance else "unavailable",
            "assigned_at": assignment.assigned_at,
            "due_at": assignment.due_at,
        })

    return results