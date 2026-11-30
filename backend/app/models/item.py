from sqlalchemy import Boolean, CheckConstraint, Column, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import TimestampMixin


class Item(Base, TimestampMixin):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    unit_of_measure = Column(String(50), nullable=False, default="units")
    reorder_level = Column(Numeric(12, 2), nullable=False, default=0)
    category_id = Column(
        Integer,
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    is_archived = Column(Boolean, default=False, nullable=False, index=True)

    __table_args__ = (
        CheckConstraint("reorder_level >= 0", name="chk_reorder_level_non_negative"),
    )

    # Relationships
    category = relationship("Category", back_populates="items")
    stock_movements = relationship(
        "StockMovement",
        back_populates="item",
        cascade="all, delete-orphan",
    )
    audit_logs = relationship(
        "ItemAuditLog",
        back_populates="item",
        cascade="all, delete-orphan",
    )
    notes = relationship(
        "ItemNote",
        back_populates="item",
        cascade="all, delete-orphan",
    )
    alert_dismissals = relationship(
        "AlertDismissal",
        back_populates="item",
        cascade="all, delete-orphan",
    )
