import uuid
from datetime import timedelta, timezone

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.events import emit_review_changed
from app.models.base import new_uuid, utcnow
from app.models.enrollment import Enrollment
from app.models.review import AcademyReview
from app.moderation import moderation_status
from app.schemas import ReviewOut, ReviewWrite

app = FastAPI(title="Academy course reviews")


def identity(
    x_org_id: str = Header(..., min_length=1, max_length=64),
    x_site_id: str = Header(..., min_length=1, max_length=64),
    x_user_id: str = Header(..., min_length=1, max_length=64),
) -> tuple[str, str, str]:
    return x_org_id, x_site_id, x_user_id


def get_enrollment(db: Session, enrollment_id: uuid.UUID, tenant: tuple[str, str, str], *, lock: bool = False) -> Enrollment:
    org_id, site_id, user_id = tenant
    query = select(Enrollment).where(
        Enrollment.id == enrollment_id, Enrollment.org_id == org_id,
        Enrollment.site_id == site_id, Enrollment.deleted_at.is_(None),
    )
    if lock:
        query = query.with_for_update()
    enrollment = db.scalar(query)
    if enrollment is None:
        raise HTTPException(status_code=404, detail={"code": "ACAD_ENROLLMENT_NOT_FOUND"})
    if enrollment.user_id != user_id:
        raise HTTPException(status_code=403, detail={"code": "ACAD_REVIEW_FORBIDDEN"})
    if enrollment.learning_status != "completed":
        raise HTTPException(status_code=403, detail={"code": "ACAD_REVIEW_NOT_COMPLETED"})
    return enrollment


def enforce_window(enrollment: Enrollment) -> None:
    end_at = enrollment.end_at
    if end_at.tzinfo is None:
        end_at = end_at.replace(tzinfo=timezone.utc)
    if utcnow() > end_at + timedelta(days=14):
        raise HTTPException(status_code=409, detail={"code": "ACAD_REVIEW_WINDOW_CLOSED"})


def review_for(db: Session, enrollment_id: uuid.UUID, tenant: tuple[str, str, str]) -> AcademyReview | None:
    org_id, site_id, _ = tenant
    return db.scalar(select(AcademyReview).where(
        AcademyReview.enrollment_id == enrollment_id, AcademyReview.org_id == org_id,
        AcademyReview.site_id == site_id, AcademyReview.deleted_at.is_(None),
    ))


def apply_payload(review: AcademyReview, payload: ReviewWrite) -> None:
    for field, value in payload.model_dump().items():
        setattr(review, field, value)
    review.status = moderation_status(review.comment)


@app.post("/api/mini/academy/enrollments/{id}/review", response_model=ReviewOut, status_code=201)
def submit_review(
    id: uuid.UUID, payload: ReviewWrite, tenant: tuple[str, str, str] = Depends(identity),
    db: Session = Depends(get_db),
) -> AcademyReview:
    enrollment = get_enrollment(db, id, tenant, lock=True)
    enforce_window(enrollment)
    if review_for(db, id, tenant) is not None:
        raise HTTPException(status_code=409, detail={"code": "ACAD_REVIEW_ALREADY_EXISTS"})
    org_id, site_id, user_id = tenant
    review = AcademyReview(
        id=new_uuid(), enrollment_id=id, user_id=user_id, org_id=org_id, site_id=site_id,
        created_by=user_id, rating_overall=payload.rating_overall, comment="", tags=[], status="visible",
    )
    apply_payload(review, payload)
    db.add(review)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail={"code": "ACAD_REVIEW_ALREADY_EXISTS"}) from exc
    emit_review_changed(db, review_id=review.id, enrollment_id=id, org_id=org_id, site_id=site_id)
    db.flush()
    return review


@app.put("/api/mini/academy/enrollments/{id}/review", response_model=ReviewOut)
def update_review(
    id: uuid.UUID, payload: ReviewWrite, tenant: tuple[str, str, str] = Depends(identity),
    db: Session = Depends(get_db),
) -> AcademyReview:
    enrollment = get_enrollment(db, id, tenant, lock=True)
    review = review_for(db, id, tenant)
    if review is None:
        raise HTTPException(status_code=404, detail={"code": "ACAD_REVIEW_NOT_FOUND"})
    now = utcnow()
    created_at = review.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    if now > created_at + timedelta(hours=24):
        raise HTTPException(status_code=409, detail={"code": "ACAD_REVIEW_IMMUTABLE"})
    if review.modified_once:
        raise HTTPException(status_code=409, detail={"code": "ACAD_REVIEW_ALREADY_MODIFIED"})
    apply_payload(review, payload)
    review.modified_once = True
    review.updated_at = now
    emit_review_changed(db, review_id=review.id, enrollment_id=enrollment.id, org_id=tenant[0], site_id=tenant[1])
    db.flush()
    return review


@app.get("/api/mini/academy/enrollments/{id}/review", response_model=ReviewOut)
def get_review(
    id: uuid.UUID, tenant: tuple[str, str, str] = Depends(identity),
    db: Session = Depends(get_db),
) -> AcademyReview:
    get_enrollment(db, id, tenant)
    review = review_for(db, id, tenant)
    if review is None:
        raise HTTPException(status_code=404, detail={"code": "ACAD_REVIEW_NOT_FOUND"})
    return review
