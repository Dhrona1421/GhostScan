"""Add account-bound, one-use organization invitations."""
from alembic import op
import sqlalchemy as sa

revision = "20261211_org_invites"
down_revision = "20261211_project_members"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("organization_invitations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recipient_user_id", sa.Integer, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("accepted_by_id", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("revoked_at", sa.DateTime(timezone=True)))
    op.create_index("ix_organization_invitations_organization_id", "organization_invitations", ["organization_id"])


def downgrade():
    raise RuntimeError("Invitation downgrade is unsupported; restore a verified backup instead.")
