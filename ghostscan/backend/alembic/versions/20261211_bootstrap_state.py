"""Add the local administrator bootstrap marker.

Revision ID: 20261211_bootstrap
Revises: 20261211_baseline

Existing legacy databases require reviewed baselining.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261211_bootstrap"
down_revision = "20261211_baseline"
branch_labels = None
depends_on = None


def upgrade():
    # Development create_all may already have created the new table. Check the
    # actual schema; do not stamp or alter the pre-existing legacy tables.
    if not sa.inspect(op.get_bind()).has_table("users"):
        raise RuntimeError("Legacy users table missing; initialize the existing schema before this targeted migration. This revision is not a full baseline.")
    if not sa.inspect(op.get_bind()).has_table("bootstrap_state"):
        op.create_table(
            "bootstrap_state",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("administrator_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.CheckConstraint("id = 1", name="ck_bootstrap_singleton"),
        )
    # Existing administrators mean setup has already happened, even if they
    # are later demoted. Do not modify accounts or credentials.
    op.execute(sa.text("""
        INSERT INTO bootstrap_state (id, administrator_id)
        SELECT 1, MIN(id) FROM users WHERE role = 'ADMIN'
        HAVING MIN(id) IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM bootstrap_state WHERE id = 1)
    """))


def downgrade():
    # Removing this marker can permit setup again if no admin remains. Restore a
    # database backup rather than downgrading as an operational rollback.
    op.drop_table("bootstrap_state")
