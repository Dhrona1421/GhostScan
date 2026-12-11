"""Stage explicit organization assignment for projects, without backfilling."""
from alembic import op
import sqlalchemy as sa

revision = "20261211_project_org"
down_revision = "20261211_orgs"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("organization_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_projects_organization_id", "organizations", ["organization_id"], ["id"])
        batch.create_index("ix_projects_organization_id", ["organization_id"])


def downgrade():
    raise RuntimeError("Project organization downgrade is unsupported; restore a verified backup instead.")
