from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Enum as SQLEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class MovementType(str, Enum):
    RECEIPT = "receipt"
    ISSUE = "issue"
    TRANSFER = "transfer"
    ADJUSTMENT = "adjustment"


class AdjustmentDirection(str, Enum):
    INCREASE = "increase"
    DECREASE = "decrease"


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    item_id = Column(
        Integer,
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    movement_type = Column(
        SQLEnum(
            MovementType,
            name="movement_type_enum",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        nullable=False,
        index=True,
    )
    # Quantity is always recorded as a strictly positive magnitude (> 0).
    quantity = Column(Numeric(12, 2), nullable=False)

    # Adjustment direction is required for adjustments and NULL for all other movement types.
    adjustment_direction = Column(
        SQLEnum(
            AdjustmentDirection,
            name="adjustment_direction_enum",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        nullable=True,
    )

    # Direct location for receipt, issue, and adjustment
    location_id = Column(
        Integer,
        ForeignKey("locations.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    # Source and destination locations for transfers
    source_location_id = Column(
        Integer,
        ForeignKey("locations.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    destination_location_id = Column(
        Integer,
        ForeignKey("locations.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    # Reason is mandatory for adjustments
    reason = Column(Text, nullable=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    idempotency_key = Column(String(255), nullable=True)
    request_hash = Column(String(64), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    __table_args__ = (
        CheckConstraint("quantity > 0", name="chk_positive_movement_quantity"),
        CheckConstraint(
            "movement_type <> 'adjustment' OR adjustment_direction IS NOT NULL",
            name="chk_adjustment_dir_required",
        ),
        CheckConstraint(
            "movement_type = 'adjustment' OR adjustment_direction IS NULL",
            name="chk_adjustment_dir_null_for_others",
        ),
        CheckConstraint(
            "movement_type <> 'adjustment' OR (reason IS NOT NULL AND length(trim(reason)) > 0)",
            name="chk_adjustment_reason_required",
        ),
        CheckConstraint(
            "movement_type = 'transfer' OR (location_id IS NOT NULL AND source_location_id IS NULL AND destination_location_id IS NULL)",
            name="chk_non_transfer_locations",
        ),
        CheckConstraint(
            "movement_type <> 'transfer' OR (location_id IS NULL AND source_location_id IS NOT NULL AND destination_location_id IS NOT NULL AND source_location_id <> destination_location_id)",
            name="chk_transfer_locations",
        ),
        UniqueConstraint("idempotency_key", name="uq_stock_movements_idempotency_key"),
        Index("ix_stock_movements_item_created", "item_id", "created_at"),
        Index("ix_stock_movements_loc_created", "location_id", "created_at"),
        Index("ix_stock_movements_type_created", "movement_type", "created_at"),
    )

    # Relationships
    item = relationship("Item", back_populates="stock_movements")
    user = relationship("User", back_populates="stock_movements")
    location = relationship(
        "Location",
        foreign_keys=[location_id],
        back_populates="stock_movements",
    )
    source_location = relationship(
        "Location",
        foreign_keys=[source_location_id],
        back_populates="outgoing_transfers",
    )
    destination_location = relationship(
        "Location",
        foreign_keys=[destination_location_id],
        back_populates="incoming_transfers",
    )


@event.listens_for(StockMovement, "before_update")
def _prevent_stock_movement_update(mapper, connection, target):
    raise ValueError("StockMovement records are immutable and cannot be updated.")


@event.listens_for(StockMovement, "before_delete")
def _prevent_stock_movement_delete(mapper, connection, target):
    raise ValueError("StockMovement records are immutable and cannot be deleted.")
