from uuid import UUID

import httpx

from src.application.llm.service import LLMProfileService
from src.core.settings import Settings
from src.infrastructure.llm.embeddings import OpenAIEmbeddingClient
from src.infrastructure.llm.responder import ResponderAgent


class UserRetrievalModelFactory:
    def __init__(
        self,
        client: httpx.AsyncClient,
        profiles: LLMProfileService,
        settings: Settings,
    ):
        self.client = client
        self.profiles = profiles
        self.settings = settings

    async def build(
        self,
        user_id: UUID,
    ) -> tuple[OpenAIEmbeddingClient, ResponderAgent]:
        config = await self.profiles.resolve(user_id)
        return (
            OpenAIEmbeddingClient(
                self.client,
                config,
                self.settings.falkordb.embedding_dim,
            ),
            ResponderAgent(self.client, config),
        )
