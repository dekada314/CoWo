from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ingestion_service.application.graph.ports import GraphStorage
from ingestion_service.application.ingestion.deletion import (
    DocumentDeletionService,
)
from ingestion_service.application.storage.file_storage import FileStorage
from ingestion_service.core.settings import Settings
from ingestion_service.infrastructure.database.repositories.ingestion_store import (
    IngestionStore,
)


class IngestionProvider(Provider):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings

    @provide(scope=Scope.APP)
    def store(
        self, sessions: async_sessionmaker[AsyncSession]
    ) -> IngestionStore:
        return IngestionStore(sessions, self.settings.pipeline)

    @provide(scope=Scope.APP)
    def deletion_service(
        self,
        store: IngestionStore,
        storage: FileStorage,
        graph: GraphStorage,
    ) -> DocumentDeletionService:
        return DocumentDeletionService(store, storage, graph)
