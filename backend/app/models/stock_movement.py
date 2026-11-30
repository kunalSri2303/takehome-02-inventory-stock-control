from datetime import datetime, timezone
from enum import Enum
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Enum as SQLEnum,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class MovementType(str, Enum):
    RECEIPT = "receipt"
    ISSUE = "issue"
    TRANSFER = "transfer"
    ADJUSTMENT = "adjustment"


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
    # Quantity is always recorded as a positive number representing the magnitude
    # Direction is determined by movement_type (or source/dest for transfers)
    quantity = Column(Numeric(12, 2), nullable=False)
    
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
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    __table_args__ = (
        CheckConstraint("quantity > 0", name="chk_positive_movement_quantity"),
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
