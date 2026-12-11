"""Add explicit viewer/editor memberships for assigned projects."""
from alembic import op
import sqlalchemy as sa
revision = "20261211_project_members"
down_revision = "20261211_project_org"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("project_members",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_member"),
        sa.CheckConstraint("role IN ('viewer', 'editor')", name="ck_project_member_role"))
    op.create_index("ix_project_members_project_id", "project_members", ["project_id"])
    op.create_index("ix_project_members_user_id", "project_members", ["user_id"])


def downgrade():
    raise RuntimeError("Project membership downgrade is unsupported; restore a verified backup instead.")
