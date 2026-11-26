"""Widen registered_users.password for argon2, drop EIONET password copies

Revision ID: 0073
Revises: 0072
Create Date: 2026-11-26 12:00:00.000000

EIONET (is_ldap) users always authenticate against LDAP, so the local hash
of their EIONET password stored at first login must not be used (it would
keep an old EIONET password working). It is removed.

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0073"
down_revision = "0072"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("registered_users", schema=None) as batch_op:
        batch_op.alter_column(
            "password",
            existing_type=sa.VARCHAR(length=60),
            type_=sa.String(length=255),
            existing_nullable=True,
        )
    op.execute("UPDATE registered_users SET password = NULL WHERE is_ldap")


def downgrade():
    # The removed EIONET hashes cannot be restored (they must not be used).
    # This fails if argon2 hashes (> 60 chars) exist: the old code cannot
    # verify them anyway, so those users would need a password reset.
    with op.batch_alter_table("registered_users", schema=None) as batch_op:
        batch_op.alter_column(
            "password",
            existing_type=sa.String(length=255),
            type_=sa.VARCHAR(length=60),
            existing_nullable=True,
        )
