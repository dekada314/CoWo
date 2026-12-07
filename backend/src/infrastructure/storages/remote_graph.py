import httpx

from src.core.logging import trace_id_var
from src.domain.exceptions import GraphStorageError


class RemoteGraphStorage:
    def __init__(self, base_url: str, token: str):
        self.base_url = base_url.rstrip("/")
        self.token = token

    async def _request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        params: dict | None = None,
    ):
        try:
            async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
                headers = {"Authorization": "Bearer " + self.token}
                if trace_id_var.get():
                    headers["X-Trace-ID"] = trace_id_var.get()
                response = await client.request(
                    method,
                    self.base_url + path,
                    headers=headers,
                    json=payload,
                    params=params,
                )
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GraphStorageError("knowledge_service_unavailable") from exc

    async def retrieve(self, embedding, user_id):
        return await self._request(
            "POST",
            "/internal/retrieval",
            {"embedding": embedding, "user_id": str(user_id)},
        )

    async def get_visual_graph(self, user_id):
        return await self._request(
            "GET", "/internal/graph", params={"user_id": str(user_id)}
        )

    async def get_card_ids_for_concept(self, concept_id, user_id):
        return await self._request(
            "GET",
            f"/internal/concepts/{concept_id}/cards",
            params={"user_id": str(user_id)},
        )
