from sqlalchemy import Boolean, Column, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import TimestampMixin


class Location(Base, TimestampMixin):
    __tablename__ = "locations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    code = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    # Relationships
    staff_assignments = relationship(
        "StaffLocationAssignment",
        back_populates="location",
        foreign_keys="[StaffLocationAssignment.location_id]",
        cascade="all, delete-orphan",
    )
    stock_movements = relationship(
        "StockMovement",
        back_populates="location",
        foreign_keys="[StockMovement.location_id]",
    )
    outgoing_transfers = relationship(
        "StockMovement",
        back_populates="source_location",
        foreign_keys="[StockMovement.source_location_id]",
    )
    incoming_transfers = relationship(
        "StockMovement",
        back_populates="destination_location",
        foreign_keys="[StockMovement.destination_location_id]",
    )
