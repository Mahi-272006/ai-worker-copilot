from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import Worker, TaskTemplate, TaskAssignment, TaskInstance, ChecklistItem, TaskChecklistProgress, Notification


def seed():
    with SessionLocal.begin() as db:
        if db.scalar(select(Worker).where(Worker.employee_id == "FT-3187")):
            return
        now = datetime.now(timezone.utc)
        worker = Worker(employee_id="FT-3187", name="Ramesh Kumar", role="Field Technician", region="North Zone")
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


if __name__ == "__main__":
    seed()
