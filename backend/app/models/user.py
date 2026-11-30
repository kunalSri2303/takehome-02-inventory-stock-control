from enum import Enum
from sqlalchemy import Boolean, Column, Integer, String, Enum as SQLEnum
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import TimestampMixin


class UserRole(str, Enum):
    MANAGER = "manager"
    STAFF = "staff"


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(
        SQLEnum(UserRole, name="user_role_enum", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=UserRole.STAFF,
        index=True,
    )
    is_active = Column(Boolean, default=True, nullable=False)

    # Relationships
    location_assignments = relationship(
        "StaffLocationAssignment",
        back_populates="user",
        foreign_keys="[StaffLocationAssignment.user_id]",
        cascade="all, delete-orphan",
    )
    stock_movements = relationship(
        "StockMovement",
        back_populates="user",
        foreign_keys="[StockMovement.user_id]",
    )
    audit_logs = relationship(
        "ItemAuditLog",
        back_populates="user",
        foreign_keys="[ItemAuditLog.changed_by_id]",
    )
    item_notes = relationship(
        "ItemNote",
        back_populates="author",
        foreign_keys="[ItemNote.author_id]",
    )
    alert_dismissals = relationship(
        "AlertDismissal",
        back_populates="user",
        foreign_keys="[AlertDismissal.dismissed_by_id]",
    )
