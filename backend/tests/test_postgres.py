import os
from datetime import datetime, timezone
from uuid import uuid4
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session
from app.db.session import engine
from app.models import Worker, TaskTemplate, TaskAssignment, TaskInstance, ChecklistItem, TaskChecklistProgress
from app.services.work import task_view, checklist_view

pytestmark = pytest.mark.skipif(os.getenv("RUN_POSTGRES_TESTS") != "1",
                                reason="Set RUN_POSTGRES_TESTS=1 for PostgreSQL integration tests")


def test_postgres_foundation():
    assert engine.dialect.name == "postgresql"
    assert engine.url.database == "ai_worker_test", "Refusing to use a non-test database"
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            expected = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == expected
            assert {"workers", "task_templates", "task_assignments", "task_instances",
                    "checklist_items", "task_checklist_progress", "notifications"} <= set(inspect(connection).get_table_names())
            with Session(bind=connection) as db:
                now = datetime.now(timezone.utc)
                worker = Worker(employee_id=f"test-{uuid4()}", name="Integration Test", role="Test", region="Test")
                template = TaskTemplate(version=1, title="Test template")
                item = ChecklistItem(position=0, title="Test item")
                template.items.append(item)
                assignment = TaskAssignment(worker=worker, template=template, assigned_at=now,
                                            due_at=now, location="Test", priority="Low")
                instance = TaskInstance(assignment=assignment)
                instance.progress.append(TaskChecklistProgress(item=item, status="complete"))
                db.add(instance)
                db.flush()
                assert task_view(instance).template_version == 1
                assert checklist_view(instance)[0].status == "complete"
                assert db.scalar(select(Worker).where(Worker.id == worker.id)) is worker
        finally:
            transaction.rollback()
