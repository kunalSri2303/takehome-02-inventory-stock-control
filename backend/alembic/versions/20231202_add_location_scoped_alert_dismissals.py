"""Scope low-stock dismissals to a location and active alert episode.

Revision ID: 20231202_location_alert_dismissals
Revises: 20231201_stock_constraints
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20231202_alert_dismissals"
down_revision: Union[str, Sequence[str], None] = "20231201_stock_constraints"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "alert_dismissals",
        sa.Column("location_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_alert_dismissals_location_id_locations",
        "alert_dismissals",
        "locations",
        ["location_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_alert_dismissals_location_id", "alert_dismissals", ["location_id"]
    )
    op.create_index(
        "uq_alert_dismissals_active_item_location",
        "alert_dismissals",
        ["item_id", "location_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true AND location_id IS NOT NULL"),
        sqlite_where=sa.text("is_active = 1 AND location_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_alert_dismissals_active_item_location", table_name="alert_dismissals")
    op.drop_index("ix_alert_dismissals_location_id", table_name="alert_dismissals")
    op.drop_constraint(
        "fk_alert_dismissals_location_id_locations", "alert_dismissals", type_="foreignkey"
    )
    op.drop_column("alert_dismissals", "location_id")
