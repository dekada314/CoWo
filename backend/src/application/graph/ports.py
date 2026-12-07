from typing import Protocol
from uuid import UUID


class GraphStorage(Protocol):
    async def retrieve(
        self, embedding: list[float], user_id: UUID
    ) -> list[dict]: ...
    async def get_visual_graph(self, user_id: UUID) -> dict: ...
    async def get_card_ids_for_concept(
        self, concept_id: str, user_id: UUID
    ) -> list[str] | None: ...
