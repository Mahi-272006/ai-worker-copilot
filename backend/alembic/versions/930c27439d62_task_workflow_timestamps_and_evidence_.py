""" task workflow timestamps and evidence requirements """
from alembic import op
import sqlalchemy as sa

revision = '930c27439d62'
down_revision = '4a744d943f6c'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("checklist_items", sa.Column(
        "requires_evidence", sa.Boolean(), nullable=False, server_default=sa.true()
    ))
    op.add_column("task_checklist_progress", sa.Column(
        "completed_at", sa.DateTime(timezone=True), nullable=True
    ))
    op.add_column("task_instances", sa.Column(
        "submitted_at", sa.DateTime(timezone=True), nullable=True
    ))
    op.add_column("task_instances", sa.Column(
        "completed_at", sa.DateTime(timezone=True), nullable=True
    ))
    op.create_table(
        "evidence_clarifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("evidence_id", sa.Uuid(), sa.ForeignKey("evidence.id"), nullable=False),
        sa.Column("worker_id", sa.Uuid(), sa.ForeignKey("workers.id"), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_evidence_clarifications_evidence_id", "evidence_clarifications", ["evidence_id"])
    op.create_index("ix_evidence_clarifications_worker_id", "evidence_clarifications", ["worker_id"])

def downgrade():
    op.drop_index("ix_evidence_clarifications_worker_id", table_name="evidence_clarifications")
    op.drop_index("ix_evidence_clarifications_evidence_id", table_name="evidence_clarifications")
    op.drop_table("evidence_clarifications")
    op.drop_column("task_instances", "completed_at")
    op.drop_column("task_instances", "submitted_at")
    op.drop_column("task_checklist_progress", "completed_at")
    op.drop_column("checklist_items", "requires_evidence")
