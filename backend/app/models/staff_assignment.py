from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base


class StaffLocationAssignment(Base):
    __tablename__ = "staff_location_assignments"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    location_id = Column(
        Integer,
        ForeignKey("locations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_by_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("user_id", "location_id", name="uq_staff_location"),
    )

    # Relationships
    user = relationship(
        "User",
        foreign_keys=[user_id],
        back_populates="location_assignments",
    )
    location = relationship(
        "Location",
        foreign_keys=[location_id],
        back_populates="staff_assignments",
    )
    assigned_by = relationship(
        "User",
        foreign_keys=[assigned_by_id],
    )
