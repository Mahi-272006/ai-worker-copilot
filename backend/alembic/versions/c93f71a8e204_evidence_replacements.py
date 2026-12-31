"""Track evidence replacements and activate them after acceptance."""
from alembic import op
import sqlalchemy as sa

revision = "c93f71a8e204"
down_revision = "b72e6a14c903"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("evidence", sa.Column("replaces_evidence_id", sa.Uuid(), nullable=True))
    op.add_column("evidence", sa.Column("replacement_activated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("evidence", sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_evidence_replaces", "evidence", "evidence", ["replaces_evidence_id"], ["id"])
    op.create_index("ix_evidence_replaces_evidence_id", "evidence", ["replaces_evidence_id"])


def downgrade():
    op.drop_index("ix_evidence_replaces_evidence_id", table_name="evidence")
    op.drop_constraint("fk_evidence_replaces", "evidence", type_="foreignkey")
    op.drop_column("evidence", "superseded_at")
    op.drop_column("evidence", "replacement_activated_at")
    op.drop_column("evidence", "replaces_evidence_id")
