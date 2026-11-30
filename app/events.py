"""Transactional outbox stub for academy.review.changed delivery."""
import uuid

from sqlalchemy.orm import Session

from app.models.review import ReviewOutbox


def emit_review_changed(db: Session, *, review_id: uuid.UUID, enrollment_id: uuid.UUID,
                        org_id: str, site_id: str) -> None:
    db.add(ReviewOutbox(
        id=uuid.uuid4(), event_name="academy.review.changed", aggregate_id=review_id,
        payload={"review_id": str(review_id), "enrollment_id": str(enrollment_id),
                 "org_id": org_id, "site_id": site_id, "recalculate_summary": True},
        org_id=org_id, site_id=site_id, created_by="review-service",
    ))
