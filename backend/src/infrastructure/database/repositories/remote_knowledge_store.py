from uuid import UUID

import httpx

from src.contracts.ingestion import KnowledgeCardView
from src.core.settings import Settings
from src.domain.exceptions import GraphStorageError


class RemoteKnowledgeStore:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def cards(
        self, job_ids: list[UUID], user_id: UUID | None = None
    ) -> dict[UUID, KnowledgeCardView]:
        if not job_ids:
            return {}
        if user_id is None or self.settings.internal_service_token is None:
            raise GraphStorageError("knowledge_service_not_configured")
        try:
            async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
                cards = {}
                for offset in range(0, len(job_ids), 2000):
                    response = await client.post(
                        f"{self.settings.ingestion_service_url.rstrip('/')}"
                        "/api/v1/ingestion/internal/cards",
                        headers={
                            "Authorization": "Bearer "
                            + self.settings.internal_service_token.get_secret_value()
                        },
                        json={
                            "user_id": str(user_id),
                            "job_ids": [
                                str(value)
                                for value in job_ids[offset : offset + 2000]
                            ],
                        },
                    )
                    response.raise_for_status()
                    for item in response.json():
                        card = KnowledgeCardView.model_validate(item)
                        cards[card.job_id] = card
                return cards
        except (httpx.HTTPError, ValueError) as exc:
            raise GraphStorageError("knowledge_service_unavailable") from exc
