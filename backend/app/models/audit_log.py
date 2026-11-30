from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class ItemAuditLog(Base):
    __tablename__ = "item_audit_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    item_id = Column(
        Integer,
        ForeignKey("items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    changed_by_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    action = Column(String(50), nullable=False)  # 'created', 'updated', 'archived', 'restored'
    field_name = Column(String(100), nullable=True)  # 'name', 'category', 'reorder_level', etc.
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    __table_args__ = (
        Index("ix_audit_logs_item_created", "item_id", "created_at"),
    )

    # Relationships
    item = relationship("Item", back_populates="audit_logs")
    user = relationship("User", back_populates="audit_logs")
