from typing import Protocol
from uuid import UUID

from src.contracts.ingestion import KnowledgeCardView


class KnowledgeStore(Protocol):
    async def cards(
        self,
        job_ids: list[UUID],
        user_id: UUID | None = None,
    ) -> dict[UUID, KnowledgeCardView]: ...
