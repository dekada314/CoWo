from dishka import Provider, Scope, provide

from src.application.knowledge.ports import KnowledgeStore
from src.core.settings import Settings
from src.infrastructure.database.repositories.remote_knowledge_store import (
    RemoteKnowledgeStore,
)


class KnowledgeStoreProvider(Provider):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings

    @provide(scope=Scope.APP)
    def store(
        self,
    ) -> KnowledgeStore:
        return RemoteKnowledgeStore(self.settings)
