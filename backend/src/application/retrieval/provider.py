from collections.abc import AsyncIterable

import httpx
from dishka import Provider, Scope, provide

from src.application.graph.ports import GraphStorage
from src.application.knowledge.ports import KnowledgeStore
from src.application.llm.service import LLMProfileService
from src.application.retrieval.service import RetrievalService
from src.core.settings import Settings
from src.infrastructure.llm.user_factory import UserRetrievalModelFactory


class RetrievalProvider(Provider):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings

    @provide(scope=Scope.APP)
    async def llm_http_client(self) -> AsyncIterable[httpx.AsyncClient]:
        async with httpx.AsyncClient(
            limits=httpx.Limits(
                max_connections=self.settings.llm.max_concurrency,
                max_keepalive_connections=self.settings.llm.max_concurrency,
            ),
            trust_env=False,
        ) as client:
            yield client

    @provide(scope=Scope.APP)
    def user_models(
        self,
        client: httpx.AsyncClient,
        profiles: LLMProfileService,
    ) -> UserRetrievalModelFactory:
        return UserRetrievalModelFactory(
            client,
            profiles,
            self.settings,
        )

    @provide(scope=Scope.APP)
    def retrieval(
        self,
        graph: GraphStorage,
        store: KnowledgeStore,
        models: UserRetrievalModelFactory,
    ) -> RetrievalService:
        return RetrievalService(
            graph,
            store,
            models,
            self.settings.retrieval,
        )
