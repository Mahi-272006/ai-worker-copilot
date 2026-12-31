from datetime import datetime, timedelta, timezone
from uuid import UUID, NAMESPACE_URL, uuid5

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import (
    Worker, TaskTemplate, TaskAssignment, TaskInstance, ChecklistItem,
    TaskChecklistProgress, Notification,
)


def seed_id(key: str):
    """Stable IDs for this demo definition and its execution records."""
    return uuid5(NAMESPACE_URL, f"ai-for-every-worker/seed/office-inventory/v1/{key}")


INVENTORY_TITLE = "Office Supply Inventory Check"
INVENTORY_DESCRIPTION = (
    "Check the available office supplies, record their quantities and identify items that need restocking."
)
INVENTORY_ITEMS = (
    ("Prepare the inventory record",
     "Open the inventory record and identify the list of supplies that need to be checked.", False),
    ("Count available supplies",
     "Check the available stock and record the quantity of each listed item.", False),
    ("Identify items needing restocking",
     "Compare the recorded quantities with the restocking requirements provided for the task. "
     "Identify items that need replenishment.", False),
    ("Submit inventory evidence",
     "Attach the completed inventory record as evidence and review the information before submitting the task.", True),
)


def _create_initial_worker_and_task(db, now):
    # Preserve the original bootstrap task for a fresh database only.
    worker = Worker(
    id=UUID("2b95f325-9c2f-4ed9-9482-fc054c7c4c39"),
    employee_id="FT-3187",
    name="Ramesh Kumar",
    role="Field Technician",
    region="North Zone",
)
    template = TaskTemplate(version=1, title="Distribution transformer inspection",
                            description="Quarterly inspection of transformer DT-114.")
    template.items = [
        ChecklistItem(position=0, title="Prepare the work area", instructions="Follow the approved site safety procedure."),
        ChecklistItem(position=1, title="Record inspection details", instructions="Record the equipment identification."),
    ]
    assignment = TaskAssignment(worker=worker, template=template, assigned_at=now,
                                due_at=now + timedelta(days=1), location="Sector 12", priority="High")
    instance = TaskInstance(assignment=assignment)
    instance.progress = [TaskChecklistProgress(item=item) for item in template.items]
    db.add(instance)
    db.flush()
    db.add(Notification(worker_id=worker.id, task_id=instance.id, type="assignment",
                        title="New task assigned", body="An inspection has been assigned."))
    return worker


def _seed_inventory(db, worker, now):
    family_id, template_id = seed_id("family"), seed_id("template")
    assignment_id, instance_id = seed_id("assignment"), seed_id("instance")
    notification_id = seed_id("notification")
    template = db.get(TaskTemplate, template_id)
    family_version = db.scalar(select(TaskTemplate).where(
        TaskTemplate.family_id == family_id, TaskTemplate.version == 1,
    ))
    same_title = db.scalars(select(TaskTemplate).where(TaskTemplate.title == INVENTORY_TITLE)).all()
    if (family_version and family_version.id != template_id) or any(t.id != template_id for t in same_title):
        raise ValueError("Inventory seed conflict: another template already uses the intended identity or title.")
    if template is None:
        if any(db.get(ChecklistItem, seed_id(f"item/{p}")) is not None for p in range(len(INVENTORY_ITEMS))):
            raise ValueError("Inventory seed conflict: a checklist ID is already in use.")
        template = TaskTemplate(id=template_id, family_id=family_id, version=1,
                                title=INVENTORY_TITLE, description=INVENTORY_DESCRIPTION)
        template.items = [
            ChecklistItem(id=seed_id(f"item/{position}"), position=position, title=title,
                          instructions=instructions, requires_evidence=required)
            for position, (title, instructions, required) in enumerate(INVENTORY_ITEMS)
        ]
        db.add(template)
        db.flush()
    else:
        expected = [(seed_id(f"item/{p}"), p, title, instructions, required)
                    for p, (title, instructions, required) in enumerate(INVENTORY_ITEMS)]
        actual = [(i.id, i.position, i.title, i.instructions, i.requires_evidence) for i in template.items]
        if (template.family_id != family_id or template.version != 1 or template.title != INVENTORY_TITLE
                or template.description != INVENTORY_DESCRIPTION or actual != expected):
            raise ValueError("Inventory seed conflict: existing template or checklist differs from version 1.")

    assignment = db.get(TaskAssignment, assignment_id)
    other = db.scalar(select(TaskAssignment.id).where(
        TaskAssignment.worker_id == worker.id, TaskAssignment.template_id == template_id,
        TaskAssignment.id != assignment_id,
    ))
    if other:
        raise ValueError("Inventory seed conflict: another assignment already references this worker and template.")
    if assignment is None:
        if db.get(TaskInstance, instance_id) is not None or db.get(Notification, notification_id) is not None:
            raise ValueError("Inventory seed conflict: instance or notification ID is already in use.")
        assignment = TaskAssignment(id=assignment_id, worker_id=worker.id, template_id=template_id,
                                    assigned_at=now, due_at=now + timedelta(days=1),
                                    location="Office", priority="Medium")
        instance = TaskInstance(id=instance_id, assignment=assignment)
        instance.progress = [TaskChecklistProgress(item=item) for item in template.items]
        db.add(instance)
        db.flush()
        db.add(Notification(id=notification_id, worker_id=worker.id, task_id=instance_id, type="assignment",
                            title="New task assigned", body="An office supply inventory check has been assigned."))
    else:
        if assignment.worker_id != worker.id or assignment.template_id != template_id:
            raise ValueError("Inventory seed conflict: assignment belongs to a different worker or template.")
        if len(assignment.instances) != 1 or assignment.instances[0].id != instance_id:
            raise ValueError("Inventory seed conflict: unexpected task instance.")
        instance = assignment.instances[0]
        if {p.item_id for p in instance.progress} != {i.id for i in template.items}:
            raise ValueError("Inventory seed conflict: checklist progress records differ.")
        notification = db.get(Notification, notification_id)
        if (notification is None or notification.worker_id != worker.id or notification.task_id != instance_id
                or notification.type != "assignment"):
            raise ValueError("Inventory seed conflict: assignment notification differs or is missing.")


def seed():
    with SessionLocal.begin() as db:
        now = datetime.now(timezone.utc)
        worker = db.scalar(select(Worker).where(Worker.employee_id == "FT-3187"))
        if worker is None:
            worker = _create_initial_worker_and_task(db, now)
        _seed_inventory(db, worker, now)


if __name__ == "__main__":
    seed()
