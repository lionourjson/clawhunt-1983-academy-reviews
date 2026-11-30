import os
import re
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app import db as app_db
from app.models import AcademyReview, Enrollment, ReviewOutbox  # noqa: F401

ADMIN_URL = os.getenv("APP_DATABASE_ADMIN_URL")
TEST_URL = os.getenv("APP_DATABASE_TEST_URL")
if not ADMIN_URL or not TEST_URL:
    raise RuntimeError("APP_DATABASE_ADMIN_URL and APP_DATABASE_TEST_URL must be set")

test_url = make_url(TEST_URL)
admin_engine = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
with admin_engine.connect() as connection:
    present = connection.execute(text("select 1 from pg_database where datname = :name"), {"name": test_url.database}).scalar()
    if not present:
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", test_url.database or ""):
            raise RuntimeError("APP_DATABASE_TEST_URL must name a simple isolated database")
        connection.execute(text(f'create database "{test_url.database}"'))
admin_engine.dispose()

# Run the actual schema migration against PostgreSQL; there is no SQLite fallback.
previous_url = os.getenv("APP_DATABASE_URL")
os.environ["APP_DATABASE_URL"] = TEST_URL
alembic_config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
command.upgrade(alembic_config, "head")
if previous_url is None:
    os.environ.pop("APP_DATABASE_URL", None)
else:
    os.environ["APP_DATABASE_URL"] = previous_url

engine = create_engine(TEST_URL, pool_pre_ping=True)
SessionMaker = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
HEADERS = {"X-Org-Id": "org-fixture", "X-Site-Id": "site-fixture", "X-User-Id": "member-fixture"}


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    connection = engine.connect()
    transaction = connection.begin()
    session = SessionMaker(bind=connection)
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db():
        yield db_session

    from app.main import app

    app.dependency_overrides[app_db.get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
