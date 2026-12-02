from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, Numeric, text
from sqlalchemy.orm import relationship

from app.core.database import Base


class AlertDismissal(Base):
    __tablename__ = "alert_dismissals"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    item_id = Column(
        Integer,
        ForeignKey("items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Nullable only for legacy item-wide dismissals created before Phase 7.
    location_id = Column(
        Integer, ForeignKey("locations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    dismissed_by_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    dismissed_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    stock_level_at_dismissal = Column(Numeric(12, 2), nullable=True)
    reorder_level_at_dismissal = Column(Numeric(12, 2), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    __table_args__ = (
        Index("ix_alert_dismissals_item_active", "item_id", "is_active"),
        Index(
            "uq_alert_dismissals_active_item_location",
            "item_id",
            "location_id",
            unique=True,
            postgresql_where=text("is_active = true AND location_id IS NOT NULL"),
            sqlite_where=text("is_active = 1 AND location_id IS NOT NULL"),
        ),
    )

    # Relationships
    item = relationship("Item", back_populates="alert_dismissals")
    user = relationship("User", back_populates="alert_dismissals")
    location = relationship("Location")
