from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, Text, event
from sqlalchemy.orm import relationship

from app.core.database import Base


class ItemNote(Base):
    __tablename__ = "item_notes"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    item_id = Column(
        Integer,
        ForeignKey("items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    note = Column(Text, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    __table_args__ = (
        Index("ix_item_notes_item_created", "item_id", "created_at"),
    )

    # Relationships
    item = relationship("Item", back_populates="notes")
    author = relationship("User", back_populates="item_notes")


@event.listens_for(ItemNote, "before_update")
def _prevent_item_note_update(mapper, connection, target):
    raise ValueError("ItemNote records are immutable and cannot be updated.")


@event.listens_for(ItemNote, "before_delete")
def _prevent_item_note_delete(mapper, connection, target):
    raise ValueError("ItemNote records are immutable and cannot be deleted.")
