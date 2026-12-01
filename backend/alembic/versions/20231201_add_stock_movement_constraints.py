"""Add adjustment_direction, idempotency_key, request_hash and movement constraints

Revision ID: 20231201_stock_constraints
Revises: e7f47ce63c93
Create Date: 2026-12-01 21:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "20231201_stock_constraints"
down_revision: Union[str, Sequence[str], None] = "e7f47ce63c93"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    adjustment_enum = sa.Enum("increase", "decrease", name="adjustment_direction_enum")
    adjustment_enum.create(bind, checkfirst=True)

    with op.batch_alter_table("stock_movements") as batch_op:
        batch_op.add_column(
            sa.Column("adjustment_direction", adjustment_enum, nullable=True)
        )
        batch_op.add_column(
            sa.Column("idempotency_key", sa.String(length=255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("request_hash", sa.String(length=64), nullable=True)
        )
        batch_op.create_unique_constraint(
            "uq_stock_movements_idempotency_key", ["idempotency_key"]
        )
        batch_op.create_check_constraint(
            "chk_adjustment_dir_required",
            "movement_type <> 'adjustment' OR adjustment_direction IS NOT NULL",
        )
        batch_op.create_check_constraint(
            "chk_adjustment_dir_null_for_others",
            "movement_type = 'adjustment' OR adjustment_direction IS NULL",
        )
        batch_op.create_check_constraint(
            "chk_adjustment_reason_required",
            "movement_type <> 'adjustment' OR (reason IS NOT NULL AND length(trim(reason)) > 0)",
        )
        batch_op.create_check_constraint(
            "chk_non_transfer_locations",
            "movement_type = 'transfer' OR (location_id IS NOT NULL AND source_location_id IS NULL AND destination_location_id IS NULL)",
        )
        batch_op.create_check_constraint(
            "chk_transfer_locations",
            "movement_type <> 'transfer' OR (location_id IS NULL AND source_location_id IS NOT NULL AND destination_location_id IS NOT NULL AND source_location_id <> destination_location_id)",
        )


def downgrade() -> None:
    with op.batch_alter_table("stock_movements") as batch_op:
        batch_op.drop_constraint("chk_transfer_locations", type_="check")
        batch_op.drop_constraint("chk_non_transfer_locations", type_="check")
        batch_op.drop_constraint("chk_adjustment_reason_required", type_="check")
        batch_op.drop_constraint("chk_adjustment_dir_null_for_others", type_="check")
        batch_op.drop_constraint("chk_adjustment_dir_required", type_="check")
        batch_op.drop_constraint("uq_stock_movements_idempotency_key", type_="unique")
        batch_op.drop_column("request_hash")
        batch_op.drop_column("idempotency_key")
        batch_op.drop_column("adjustment_direction")

    bind = op.get_bind()
    sa.Enum(name="adjustment_direction_enum").drop(bind, checkfirst=True)
