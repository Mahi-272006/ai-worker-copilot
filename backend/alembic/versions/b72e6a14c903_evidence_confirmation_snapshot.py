"""Record explicit confirmation of a specific extraction assessment."""
from alembic import op
import sqlalchemy as sa

revision = "b72e6a14c903"
down_revision = "930c27439d62"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("evidence_validations", sa.Column("extraction_fingerprint", sa.String(64), nullable=True))
    op.add_column("evidence_clarifications", sa.Column("confirmed_validation_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_clarification_confirmed_validation", "evidence_clarifications",
        "evidence_validations", ["confirmed_validation_id"], ["id"],
    )


def downgrade():
    op.drop_constraint("fk_clarification_confirmed_validation", "evidence_clarifications", type_="foreignkey")
    op.drop_column("evidence_clarifications", "confirmed_validation_id")
    op.drop_column("evidence_validations", "extraction_fingerprint")
