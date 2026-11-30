import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, func

from app.models.enrollment import Enrollment
from app.models.review import AcademyReview, ReviewOutbox
from tests.conftest import HEADERS

PATH = "/api/mini/academy/enrollments/{}/review"
PAYLOAD = {"rating_overall": 5, "comment": "课程内容清晰", "tags": ["内容充实"], "is_anonymous": True}


def enrollment(db_session, *, status="completed", end_at=None, user_id="member-fixture", org="org-fixture", site="site-fixture"):
    row = Enrollment(id=uuid.uuid4(), user_id=user_id, learning_status=status,
                     end_at=end_at or datetime.now(timezone.utc) - timedelta(days=1),
                     org_id=org, site_id=site, created_by="fixture")
    db_session.add(row)
    db_session.flush()
    return row


def test_absent_enrollment_cannot_submit_review(client, db_session):
    row = enrollment(db_session, status="absent")
    response = client.post(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ACAD_REVIEW_NOT_COMPLETED"


def test_other_member_is_forbidden(client, db_session):
    row = enrollment(db_session)
    headers = {**HEADERS, "X-User-Id": "other-member"}
    response = client.post(PATH.format(row.id), json=PAYLOAD, headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ACAD_REVIEW_FORBIDDEN"


def test_cross_org_enrollment_is_not_disclosed(client, db_session):
    row = enrollment(db_session, org="another-org")
    response = client.post(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    assert response.status_code == 404


def test_review_window_expired_on_day_15(client, db_session, monkeypatch):
    from app import main
    now = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(main, "utcnow", lambda: now)
    row = enrollment(db_session, end_at=now - timedelta(days=15))
    response = client.post(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ACAD_REVIEW_WINDOW_CLOSED"


def test_review_window_includes_exact_14_day_boundary(client, db_session, monkeypatch):
    from app import main
    now = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(main, "utcnow", lambda: now)
    row = enrollment(db_session, end_at=now - timedelta(days=14))
    response = client.post(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    assert response.status_code == 201


def test_sensitive_comment_is_pending_and_emits_recalc_event(client, db_session):
    row = enrollment(db_session)
    response = client.post(PATH.format(row.id), json={**PAYLOAD, "comment": "包含违规词的虚构内容"}, headers=HEADERS)
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    event = db_session.scalar(select(ReviewOutbox).where(ReviewOutbox.aggregate_id == uuid.UUID(response.json()["id"])))
    assert event.event_name == "academy.review.changed"
    assert event.payload["recalculate_summary"] is True


def test_clean_comment_is_visible(client, db_session):
    row = enrollment(db_session)
    response = client.post(PATH.format(row.id), json={**PAYLOAD, "comment": "讲解清楚"}, headers=HEADERS)
    assert response.status_code == 201
    assert response.json()["status"] == "visible"


def test_repeat_post_conflicts_and_does_not_duplicate_event(client, db_session):
    row = enrollment(db_session)
    first = client.post(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    second = client.post(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    assert first.status_code == 201
    assert second.status_code == 409
    assert db_session.scalar(select(func.count()).select_from(AcademyReview)) == 1
    assert db_session.scalar(select(func.count()).select_from(ReviewOutbox)) == 1


def test_put_is_allowed_once_and_get_returns_review(client, db_session):
    row = enrollment(db_session)
    created = client.post(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    assert created.status_code == 201
    changed = client.put(PATH.format(row.id), json={**PAYLOAD, "rating_overall": 4}, headers=HEADERS)
    assert changed.status_code == 200
    assert changed.json()["rating_overall"] == 4
    assert client.put(PATH.format(row.id), json=PAYLOAD, headers=HEADERS).status_code == 409
    fetched = client.get(PATH.format(row.id), headers=HEADERS)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == created.json()["id"]
    assert db_session.scalar(select(func.count()).select_from(ReviewOutbox)) == 2


def test_put_after_25_hours_is_immutable(client, db_session):
    row = enrollment(db_session)
    created = client.post(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    review = db_session.get(AcademyReview, uuid.UUID(created.json()["id"]))
    review.created_at = datetime.now(timezone.utc) - timedelta(hours=25)
    db_session.flush()
    response = client.put(PATH.format(row.id), json=PAYLOAD, headers=HEADERS)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ACAD_REVIEW_IMMUTABLE"


@pytest.mark.parametrize("payload", [
    {}, {"rating_overall": 0}, {"rating_overall": 6}, {"rating_overall": True},
    {"rating_overall": 3, "rating_content": 0},
    {"rating_overall": 3, "comment": "字" * 301},
    {"rating_overall": 3, "tags": ["未知短语"]},
    {"rating_overall": 3, "tags": ["内容充实"] * 2},
    {"rating_overall": 3, "tags": ["内容充实", "讲师专业", "组织有序", "场地舒适", "值得推荐", "内容充实"]},
    {"rating_overall": 3, "is_anonymous": "yes"},
    {"rating_overall": 3, "extra_field": "reject"},
])
def test_invalid_payload_is_rejected(client, db_session, payload):
    row = enrollment(db_session)
    response = client.post(PATH.format(row.id), json=payload, headers=HEADERS)
    assert response.status_code == 422


def test_comment_length_300_and_tag_limit_5_are_accepted(client, db_session):
    row = enrollment(db_session)
    body = {"rating_overall": 1, "comment": "字" * 300,
            "tags": ["内容充实", "讲师专业", "组织有序", "场地舒适", "值得推荐"]}
    response = client.post(PATH.format(row.id), json=body, headers=HEADERS)
    assert response.status_code == 201
    assert len(response.json()["comment"]) == 300
    assert len(response.json()["tags"]) == 5


def test_missing_identity_and_malformed_uuid_are_rejected(client):
    assert client.get(PATH.format(uuid.uuid4())).status_code == 422
    assert client.post("/api/mini/academy/enrollments/not-a-uuid/review", json=PAYLOAD, headers=HEADERS).status_code == 422


def test_concurrent_posts_create_one_review_and_one_event():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from fastapi.testclient import TestClient
    from sqlalchemy import delete

    from app import db as app_db
    from app.main import app
    from tests.conftest import SessionMaker

    row = Enrollment(id=uuid.uuid4(), user_id=HEADERS["X-User-Id"], learning_status="completed",
                     end_at=datetime.now(timezone.utc) - timedelta(days=1),
                     org_id=HEADERS["X-Org-Id"], site_id=HEADERS["X-Site-Id"], created_by="fixture")
    with SessionMaker.begin() as setup:
        setup.add(row)
        setup.flush()
    enrollment_id = row.id

    def request_session():
        session = SessionMaker()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[app_db.get_db] = request_session
    barrier = Barrier(2)
    try:
        with TestClient(app) as concurrent_client:
            def submit():
                barrier.wait(timeout=10)
                return concurrent_client.post(PATH.format(enrollment_id), json=PAYLOAD, headers=HEADERS)

            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = [future.result(timeout=20) for future in [pool.submit(submit), pool.submit(submit)]]
        assert sorted(response.status_code for response in responses) == [201, 409]
        with SessionMaker() as verify:
            assert verify.scalar(select(func.count()).select_from(AcademyReview).where(
                AcademyReview.enrollment_id == enrollment_id)) == 1
            assert verify.scalar(select(func.count()).select_from(ReviewOutbox).where(
                ReviewOutbox.aggregate_id == select(AcademyReview.id).where(
                    AcademyReview.enrollment_id == enrollment_id).scalar_subquery())) == 1
    finally:
        app.dependency_overrides.pop(app_db.get_db, None)
        with SessionMaker.begin() as cleanup:
            review_ids = cleanup.scalars(select(AcademyReview.id).where(
                AcademyReview.enrollment_id == enrollment_id)).all()
            if review_ids:
                cleanup.execute(delete(ReviewOutbox).where(ReviewOutbox.aggregate_id.in_(review_ids)))
                cleanup.execute(delete(AcademyReview).where(AcademyReview.id.in_(review_ids)))
            cleanup.execute(delete(Enrollment).where(Enrollment.id == enrollment_id))
