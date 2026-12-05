import httpx

from ingestion_service.application.ingestion.contracts import IngestionError
from ingestion_service.core.logging import trace_id_var
from ingestion_service.core.settings import Settings


class RemoteGraph:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def _post(self, path: str, payload: dict):
        try:
            async with httpx.AsyncClient(
                timeout=600, trust_env=False
            ) as client:
                headers = {
                    "Authorization": "Bearer "
                    + self.settings.backend.service_token.get_secret_value()
                }
                if trace_id_var.get():
                    headers["X-Trace-ID"] = trace_id_var.get()
                response = await client.post(
                    self.settings.knowledge_url.rstrip("/") + path,
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise IngestionError(
                "knowledge_service_unavailable", retryable=True
            ) from exc

    async def project(self, claim, card):
        await self._post(
            "/internal/projections",
            {
                "claim": {
                    "id": str(claim.id),
                    "user_id": str(claim.user_id) if claim.user_id else None,
                },
                "card": card.model_dump(mode="json"),
            },
        )

    async def remove_cards(self, card_ids, user_id):
        await self._post(
            "/internal/cards/delete", {"ids": card_ids, "user_id": str(user_id)}
        )

    async def run(self):
        await self._post("/internal/clustering", {})
