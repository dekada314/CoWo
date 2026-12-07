from dishka import Provider, Scope, provide
from types_aiobotocore_s3 import S3Client

from src.application.graph.ports import GraphStorage
from src.application.interfaces.storages.file_storage import FileStorage
from src.core.settings import Settings
from src.infrastructure.storages.minio import MinioFileStorage
from src.infrastructure.storages.remote_graph import RemoteGraphStorage


class StorageProvider(Provider):
    def __init__(self, config: Settings, scope=None, component=None, when=None):
        super().__init__(scope, component, when)
        self._config = config

    @provide(scope=Scope.APP)
    async def file_service(self, minio_client: S3Client) -> FileStorage:
        return MinioFileStorage(client=minio_client, config=self._config.minio)

    @provide(scope=Scope.APP)
    async def graph_storage(self) -> GraphStorage:
        token = self._config.internal_service_token
        return RemoteGraphStorage(
            self._config.knowledge_service_url,
            token.get_secret_value() if token else "",
        )
