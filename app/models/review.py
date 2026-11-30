import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, Uuid, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base


class AcademyReview(AuditMixin, Base):
    __tablename__ = "academy_reviews"
    __table_args__ = (
        UniqueConstraint("enrollment_id", "org_id", "site_id", name="uq_academy_review_enrollment_tenant"),
        CheckConstraint("rating_overall between 1 and 5", name="ck_review_overall_range"),
        CheckConstraint("rating_content is null or rating_content between 1 and 5", name="ck_review_content_range"),
        CheckConstraint("rating_instructor is null or rating_instructor between 1 and 5", name="ck_review_instructor_range"),
        CheckConstraint("rating_organization is null or rating_organization between 1 and 5", name="ck_review_organization_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("academy_enrollments.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    rating_overall: Mapped[int] = mapped_column(Integer, nullable=False)
    rating_content: Mapped[int | None] = mapped_column(Integer)
    rating_instructor: Mapped[int | None] = mapped_column(Integer)
    rating_organization: Mapped[int | None] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    modified_once: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ReviewOutbox(AuditMixin, Base):
    __tablename__ = "academy_review_outbox"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    event_name: Mapped[str] = mapped_column(String(80), nullable=False)
    aggregate_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
