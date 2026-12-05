from collections.abc import AsyncIterator

import aioboto3
from botocore.config import Config
from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from types_aiobotocore_s3 import S3Client

from ingestion_service.application.graph.ports import GraphStorage
from ingestion_service.application.storage.file_storage import FileStorage
from ingestion_service.core.settings import Settings
from ingestion_service.infrastructure.storages.minio import MinioFileStorage
from ingestion_service.infrastructure.storages.remote_graph import RemoteGraph


class InfrastructureProvider(Provider):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings

    @provide(scope=Scope.APP)
    async def sessions(self) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
        engine = create_async_engine(
            self.settings.database.url, pool_pre_ping=True
        )
        try:
            yield async_sessionmaker(engine, expire_on_commit=False)
        finally:
            await engine.dispose()

    @provide(scope=Scope.APP)
    async def s3(self) -> AsyncIterator[S3Client]:
        config = self.settings.minio
        async with aioboto3.Session().client(
            "s3",
            endpoint_url=config.endpoint_url,
            aws_access_key_id=config.access_key.get_secret_value(),
            aws_secret_access_key=config.secret_key.get_secret_value(),
            config=Config(signature_version="s3v4"),
        ) as client:
            yield client

    @provide(scope=Scope.APP)
    def storage(self, client: S3Client) -> FileStorage:
        return MinioFileStorage(client, self.settings.minio)

    @provide(scope=Scope.APP)
    def graph(self) -> GraphStorage:
        return RemoteGraph(self.settings)
