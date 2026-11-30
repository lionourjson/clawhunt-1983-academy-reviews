import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base


class Enrollment(AuditMixin, Base):
    """S3-MINI enrollment interface stub; seeded by integration/tests."""
    __tablename__ = "academy_enrollments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    learning_status: Mapped[str] = mapped_column(String(32), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
