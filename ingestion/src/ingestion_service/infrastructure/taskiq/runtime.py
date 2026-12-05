from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass

import aioboto3
import httpx
from botocore.config import Config
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ingestion_service.application.ingestion.runner import IngestionRunner
from ingestion_service.application.ingestion.s3_cleanup import S3Cleanup
from ingestion_service.core.settings import Settings
from ingestion_service.infrastructure.database.repositories.ingestion_store import (
    IngestionStore,
)
from ingestion_service.infrastructure.llm.analyst import AnalystAgent
from ingestion_service.infrastructure.llm.factory import (
    UserIngestionModelFactory,
)
from ingestion_service.infrastructure.llm.profiles import RemoteProfiles
from ingestion_service.infrastructure.storages.minio import MinioFileStorage
from ingestion_service.infrastructure.storages.remote_graph import RemoteGraph
from ingestion_service.pipelines.ingestion.parsing.async_parser import (
    SubprocessParser,
)
from ingestion_service.pipelines.ingestion.pipeline.pipeline import (
    IngestionPipeline,
)


@dataclass(frozen=True)
class WorkerServices:
    runner: IngestionRunner
    s3_cleanup: S3Cleanup
    community_agent: RemoteGraph


@asynccontextmanager
async def worker_runtime(settings: Settings):
    async with AsyncExitStack() as stack:
        engine = create_async_engine(
            settings.database.url,
            pool_pre_ping=True,
            pool_size=3,
            max_overflow=2,
        )
        stack.push_async_callback(engine.dispose)
        store = IngestionStore(
            async_sessionmaker(engine, expire_on_commit=False),
            settings.pipeline,
        )
        s3 = await stack.enter_async_context(
            aioboto3.Session().client(
                "s3",
                endpoint_url=settings.minio.endpoint_url,
                aws_access_key_id=settings.minio.access_key.get_secret_value(),
                aws_secret_access_key=settings.minio.secret_key.get_secret_value(),
                config=Config(
                    signature_version="s3v4",
                    connect_timeout=10,
                    read_timeout=60,
                    max_pool_connections=8,
                ),
            )
        )
        http = await stack.enter_async_context(
            httpx.AsyncClient(
                limits=httpx.Limits(
                    max_connections=settings.llm.max_concurrency,
                    max_keepalive_connections=settings.llm.max_concurrency,
                ),
                trust_env=False,
            )
        )
        storage = MinioFileStorage(s3, settings.minio)
        profiles = RemoteProfiles(http, settings)
        graph_storage = RemoteGraph(settings)
        parser = SubprocessParser(settings)
        pipeline = IngestionPipeline(parser, AnalystAgent(http, settings.llm))
        projector = graph_storage
        community_agent = graph_storage
        yield WorkerServices(
            runner=IngestionRunner(
                store,
                storage,
                pipeline,
                projector,
                settings.pipeline,
                settings.app.max_upload_size_mb * 1024 * 1024,
                UserIngestionModelFactory(
                    http,
                    profiles,
                    parser,
                    graph_storage,
                    settings,
                ),
            ),
            s3_cleanup=S3Cleanup(store, storage, settings.pipeline),
            community_agent=community_agent,
        )
