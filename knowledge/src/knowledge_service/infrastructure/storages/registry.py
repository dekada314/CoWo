import asyncio
from uuid import UUID

from falkordb.asyncio import FalkorDB

from knowledge_service.infrastructure.storages.falkor import FalkorDBStorage


class GraphRegistry:
    def __init__(self, client: FalkorDB, prefix: str, dimension: int):
        self.client = client
        self.prefix = prefix + "_user_"
        self.dimension = dimension
        self._graphs: dict[UUID, FalkorDBStorage] = {}
        self._lock = asyncio.Lock()

    async def for_user(self, user_id: UUID) -> FalkorDBStorage:
        async with self._lock:
            graph = self._graphs.get(user_id)
            if graph is None:
                graph = FalkorDBStorage(self.client, self.prefix + user_id.hex)
                await graph.ensure_schema(self.dimension)
                self._graphs[user_id] = graph
            return graph

    async def user_ids(self) -> list[UUID]:
        names = await self.client.execute_command("GRAPH.LIST")
        result = []
        for name in names:
            name = name.decode() if isinstance(name, bytes) else name
            if not isinstance(name, str) or not name.startswith(self.prefix):
                continue
            suffix = name[len(self.prefix) :]
            try:
                user_id = UUID(hex=suffix)
            except ValueError:
                continue
            if suffix == user_id.hex:
                result.append(user_id)
        return result
