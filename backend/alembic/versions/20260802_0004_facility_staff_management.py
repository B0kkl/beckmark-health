# Facility and staff account management
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260802_0004"
down_revision: Union[str, None] = "20260730_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("phone", sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column("email", sa.String(length=180), nullable=True))
        batch_op.add_column(
            sa.Column(
                "professional_registration_number",
                sa.String(length=120),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "is_facility_admin",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "must_change_password",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(sa.Column("created_by_user_id", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)
        )

    users = sa.table(
        "users",
        sa.column("username", sa.String()),
        sa.column("is_facility_admin", sa.Boolean()),
    )
    op.execute(
        users.update()
        .where(users.c.username == "dr.kunje")
        .values(is_facility_admin=True)
    )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("last_login_at")
        batch_op.drop_column("created_by_user_id")
        batch_op.drop_column("must_change_password")
        batch_op.drop_column("is_facility_admin")
        batch_op.drop_column("professional_registration_number")
        batch_op.drop_column("email")
        batch_op.drop_column("phone")
