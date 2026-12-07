from uuid import UUID

import httpx

from knowledge_service.core.logging import trace_id_var
from knowledge_service.core.settings import Settings


class RemoteProfiles:
    def __init__(self, client: httpx.AsyncClient, settings: Settings):
        self.client = client
        self.settings = settings

    async def resolve(self, user_id: UUID | None):
        if user_id is None:
            return self.settings.llm
        headers = {
            "Authorization": "Bearer "
            + self.settings.backend.service_token.get_secret_value()
        }
        if trace_id_var.get():
            headers["X-Trace-ID"] = trace_id_var.get()
        response = await self.client.get(
            f"{self.settings.backend.base_url.rstrip('/')}/api/v1/internal/users/{user_id}/model",
            headers=headers,
            timeout=self.settings.backend.timeout_seconds,
        )
        response.raise_for_status()
        return self.settings.llm.model_copy(
            update=self.settings.llm.model_validate(response.json()).model_dump(
                include={
                    "base_url",
                    "api_key",
                    "model_analyst",
                    "embedding_base_url",
                    "embedding_api_key",
                    "model_embedding",
                    "embedding_dimensions",
                }
            )
        )
