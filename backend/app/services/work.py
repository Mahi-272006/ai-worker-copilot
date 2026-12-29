from app.models import TaskInstance
from app.schemas.work import TaskOut, ProgressOut, ChecklistItemOut


def task_view(instance: TaskInstance) -> TaskOut:
    assignment = instance.assignment
    template = assignment.template
    return TaskOut(id=instance.id, template_id=template.id, template_version=template.version,
                   title=template.title, description=template.description,
                   location=assignment.location, priority=assignment.priority, status=instance.status,
                   assigned_at=assignment.assigned_at, due_at=assignment.due_at)


def checklist_view(instance: TaskInstance) -> list[ProgressOut]:
    progress = {p.item_id: p.status for p in instance.progress}
    return [ProgressOut(item=ChecklistItemOut.model_validate(item), status=progress.get(item.id, "pending"))
            for item in instance.assignment.template.items]
