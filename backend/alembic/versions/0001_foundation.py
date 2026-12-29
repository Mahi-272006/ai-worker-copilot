"""Initial workforce tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def common():
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade():
    op.create_table("workers", *common(),
        sa.Column("employee_id", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("role", sa.String(100), nullable=False),
        sa.Column("region", sa.String(100), nullable=False))
    op.create_table("task_templates", *common(),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.UniqueConstraint("family_id", "version"),
        sa.CheckConstraint("version > 0"))
    op.create_table("task_assignments", *common(),
        sa.Column("worker_id", sa.Uuid(), sa.ForeignKey("workers.id"), nullable=False),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("task_templates.id"), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location", sa.String(200), nullable=False),
        sa.Column("priority", sa.String(10), nullable=False),
        sa.CheckConstraint("priority IN ('High','Medium','Low')"))
    op.create_index("ix_task_assignments_worker_id", "task_assignments", ["worker_id"])
    op.create_table("task_instances", *common(),
        sa.Column("assignment_id", sa.Uuid(), sa.ForeignKey("task_assignments.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.CheckConstraint("status IN ('pending','in_progress','submitted','completed')"))
    op.create_index("ix_task_instances_assignment_id", "task_instances", ["assignment_id"])
    op.create_table("checklist_items", *common(),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("task_templates.id"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.UniqueConstraint("template_id", "position"),
        sa.CheckConstraint("position >= 0"))
    op.create_index("ix_checklist_items_template_id", "checklist_items", ["template_id"])
    op.create_table("task_checklist_progress", *common(),
        sa.Column("instance_id", sa.Uuid(), sa.ForeignKey("task_instances.id"), nullable=False),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("checklist_items.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.UniqueConstraint("instance_id", "item_id"),
        sa.CheckConstraint("status IN ('pending','attention','complete')"))
    op.create_index("ix_task_checklist_progress_instance_id", "task_checklist_progress", ["instance_id"])
    op.create_table("notifications", *common(),
        sa.Column("worker_id", sa.Uuid(), sa.ForeignKey("workers.id"), nullable=False),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("task_instances.id")),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("read", sa.Boolean(), nullable=False),
        sa.CheckConstraint("type IN ('assignment','deadline','feedback','evidence','approval','rejection','completion')"))
    op.create_index("ix_notifications_worker_id", "notifications", ["worker_id"])
    op.create_index("ix_notifications_worker_read", "notifications", ["worker_id", "read"])


def downgrade():
    for name in ("notifications", "task_checklist_progress", "checklist_items",
                 "task_instances", "task_assignments", "task_templates", "workers"):
        op.drop_table(name)
