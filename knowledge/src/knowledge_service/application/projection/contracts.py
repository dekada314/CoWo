from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ShortText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Summary = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class Topic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: ShortText
    description: ShortText


class KnowledgeCard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: Summary
    key_points: list[ShortText] = Field(min_length=1, max_length=12)
    community: Topic
    domain: Topic
    concepts: list[Topic] = Field(min_length=1, max_length=8)


class ProjectionClaim(BaseModel):
    id: UUID
    user_id: UUID


class IngestionError(Exception):
    def __init__(self, code: str, *, retryable: bool = False):
        super().__init__(code)
        self.retryable = retryable
