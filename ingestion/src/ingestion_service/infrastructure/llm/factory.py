from uuid import UUID

import httpx

from ingestion_service.application.graph.ports import GraphStorage
from ingestion_service.core.settings import Settings
from ingestion_service.infrastructure.llm.analyst import AnalystAgent
from ingestion_service.infrastructure.llm.profiles import RemoteProfiles
from ingestion_service.pipelines.ingestion.parsing.async_parser import (
    SubprocessParser,
)
from ingestion_service.pipelines.ingestion.pipeline.pipeline import (
    IngestionPipeline,
)


class UserIngestionModelFactory:
    def __init__(
        self,
        client: httpx.AsyncClient,
        profiles: RemoteProfiles,
        parser: SubprocessParser,
        graph: GraphStorage,
        settings: Settings,
    ):
        self.client = client
        self.profiles = profiles
        self.parser = parser
        self.graph = graph
        self.settings = settings

    async def build(
        self,
        user_id: UUID | None,
    ) -> tuple[IngestionPipeline, GraphStorage]:
        config = await self.profiles.resolve(user_id)
        pipeline = IngestionPipeline(
            self.parser, AnalystAgent(self.client, config)
        )
        return pipeline, self.graph
