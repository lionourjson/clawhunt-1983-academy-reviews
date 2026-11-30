"""Create enrollment interface stub, review records, and transactional event outbox."""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def audit_columns():
    return [
        sa.Column("org_id", sa.String(64), nullable=False),
        sa.Column("site_id", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", sa.String(64)),
    ]


def upgrade():
    op.create_table(
        "academy_enrollments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("learning_status", sa.String(32), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        *audit_columns(),
    )
    op.create_index("ix_academy_enrollments_user_id", "academy_enrollments", ["user_id"])
    op.create_table(
        "academy_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("enrollment_id", sa.Uuid(), sa.ForeignKey("academy_enrollments.id"), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("rating_overall", sa.Integer(), nullable=False),
        sa.Column("rating_content", sa.Integer()),
        sa.Column("rating_instructor", sa.Integer()),
        sa.Column("rating_organization", sa.Integer()),
        sa.Column("comment", sa.String(300), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("is_anonymous", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("modified_once", sa.Boolean(), nullable=False),
        *audit_columns(),
        sa.UniqueConstraint("enrollment_id", "org_id", "site_id", name="uq_academy_review_enrollment_tenant"),
        sa.CheckConstraint("rating_overall between 1 and 5", name="ck_review_overall_range"),
        sa.CheckConstraint("rating_content is null or rating_content between 1 and 5", name="ck_review_content_range"),
        sa.CheckConstraint("rating_instructor is null or rating_instructor between 1 and 5", name="ck_review_instructor_range"),
        sa.CheckConstraint("rating_organization is null or rating_organization between 1 and 5", name="ck_review_organization_range"),
    )
    op.create_table(
        "academy_review_outbox",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("event_name", sa.String(80), nullable=False),
        sa.Column("aggregate_id", sa.Uuid(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        *audit_columns(),
    )


def downgrade():
    op.drop_table("academy_review_outbox")
    op.drop_table("academy_reviews")
    op.drop_index("ix_academy_enrollments_user_id", table_name="academy_enrollments")
    op.drop_table("academy_enrollments")
