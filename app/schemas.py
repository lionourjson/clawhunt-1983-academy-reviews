from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

REVIEW_TAGS = frozenset({"内容充实", "讲师专业", "组织有序", "场地舒适", "值得推荐"})


class ReviewWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating_overall: int = Field(ge=1, le=5, strict=True)
    rating_content: int | None = Field(default=None, ge=1, le=5, strict=True)
    rating_instructor: int | None = Field(default=None, ge=1, le=5, strict=True)
    rating_organization: int | None = Field(default=None, ge=1, le=5, strict=True)
    comment: str = Field(default="", max_length=300)
    tags: list[str] = Field(default_factory=list, max_length=5)
    is_anonymous: bool = Field(default=False, strict=True)

    @field_validator("tags")
    @classmethod
    def tags_must_be_predefined_and_unique(cls, tags: list[str]) -> list[str]:
        if len(set(tags)) != len(tags):
            raise ValueError("tags must not contain duplicates")
        if not set(tags).issubset(REVIEW_TAGS):
            raise ValueError("unknown review tag")
        return tags


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    enrollment_id: UUID
    rating_overall: int
    rating_content: int | None
    rating_instructor: int | None
    rating_organization: int | None
    comment: str
    tags: list[str]
    is_anonymous: bool
    status: str
    created_at: datetime
    updated_at: datetime
