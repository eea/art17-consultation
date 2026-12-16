"""registered_users.active is enforced at login: NULL becomes active

Revision ID: 0074
Revises: 0073
Create Date: 2026-12-11 12:00:00.000000

Until now the "Active" flag was not checked at login. From now on a user with
active = false cannot log in. Users without a value (NULL) keep their access.

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0074"
down_revision = "0073"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("UPDATE registered_users SET active = true WHERE active IS NULL")
    with op.batch_alter_table("registered_users", schema=None) as batch_op:
        batch_op.alter_column(
            "active",
            existing_type=sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        )


def downgrade():
    with op.batch_alter_table("registered_users", schema=None) as batch_op:
        batch_op.alter_column(
            "active",
            existing_type=sa.Boolean(),
            nullable=True,
            server_default=None,
        )
