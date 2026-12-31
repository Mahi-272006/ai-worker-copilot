"""Link new worker explanations to their validation request."""
from alembic import op
import sqlalchemy as sa

revision = "d41c8f2a671b"
down_revision = "c93f71a8e204"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("evidence_clarifications", sa.Column("requested_validation_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_clarification_requested_validation", "evidence_clarifications",
                          "evidence_validations", ["requested_validation_id"], ["id"])
    op.create_index("ix_evidence_clarifications_requested_validation_id", "evidence_clarifications", ["requested_validation_id"])


def downgrade():
    op.drop_index("ix_evidence_clarifications_requested_validation_id", table_name="evidence_clarifications")
    op.drop_constraint("fk_clarification_requested_validation", "evidence_clarifications", type_="foreignkey")
    op.drop_column("evidence_clarifications", "requested_validation_id")
