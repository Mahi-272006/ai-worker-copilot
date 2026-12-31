"""Track ownership of evidence processing attempts."""
from alembic import op
import sqlalchemy as sa

revision = "e8b6f4c219ad"
down_revision = "d41c8f2a671b"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("evidence", sa.Column("processing_attempt_id", sa.Uuid(), nullable=True))
    op.add_column("evidence", sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("evidence", sa.Column("processing_attempt_count", sa.Integer(), nullable=False, server_default="0"))
    op.create_unique_constraint("uq_evidence_processing_attempt_id", "evidence", ["processing_attempt_id"])
    op.create_check_constraint("ck_evidence_processing_attempt_count", "evidence", "processing_attempt_count >= 0")


def downgrade():
    op.drop_constraint("ck_evidence_processing_attempt_count", "evidence", type_="check")
    op.drop_constraint("uq_evidence_processing_attempt_id", "evidence", type_="unique")
    op.drop_column("evidence", "processing_attempt_count")
    op.drop_column("evidence", "processing_started_at")
    op.drop_column("evidence", "processing_attempt_id")
