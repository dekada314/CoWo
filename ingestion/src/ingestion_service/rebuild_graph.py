import argparse
import asyncio
from types import SimpleNamespace
from uuid import UUID

import httpx
import structlog
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ingestion_service.core.logging import configure_logging
from ingestion_service.core.settings import get_settings
from ingestion_service.domain.enums import JobStatus
from ingestion_service.infrastructure.database.repositories.ingestion_store import (
    IngestionStore,
)
from ingestion_service.infrastructure.storages.remote_graph import RemoteGraph

logger = structlog.get_logger(__name__)


async def rebuild(user_id: UUID, apply: bool) -> None:
    settings = get_settings()
    configure_logging("graph-rebuild", settings.logging)
    engine = create_async_engine(settings.database.url, pool_pre_ping=True)
    store = IngestionStore(
        async_sessionmaker(engine, expire_on_commit=False), settings.pipeline
    )
    graph = RemoteGraph(settings)
    try:
        async with httpx.AsyncClient(timeout=60, trust_env=False) as client:

            async def indexed_ids() -> set[str]:
                response = await client.get(
                    settings.knowledge_url.rstrip("/") + "/internal/graph",
                    params={"user_id": str(user_id)},
                    headers={
                        "Authorization": "Bearer "
                        + settings.backend.service_token.get_secret_value()
                    },
                )
                response.raise_for_status()
                return {
                    card_id
                    for concept in response.json()["concepts"]
                    for card_id in concept["card_ids"]
                }

            indexed = await indexed_ids()
            offset = 0
            restored = 0
            missing = 0
            while jobs := await store.list_documents(user_id, offset=offset):
                offset += len(jobs)
                for job in jobs:
                    if (
                        job.status != JobStatus.COMPLETED
                        or str(job.id) in indexed
                    ):
                        continue
                    card = await store.card(job.id, user_id)
                    if card is None:
                        raise RuntimeError(
                            f"completed_job_without_card: {job.id}"
                        )
                    missing += 1
                    if not apply:
                        continue
                    await graph.project(
                        SimpleNamespace(id=job.id, user_id=user_id),
                        card.analysis,
                    )
                    if str(job.id) not in await indexed_ids():
                        raise RuntimeError(
                            f"graph_projection_not_visible: {job.id}"
                        )
                    indexed.add(str(job.id))
                    restored += 1
                    logger.info(
                        "graph_card_restored",
                        job_id=str(job.id),
                        user_id=str(user_id),
                    )
            logger.info(
                "graph_rebuild_completed",
                user_id=str(user_id),
                missing=missing,
                restored=restored,
                dry_run=not apply,
            )
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", type=UUID, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(rebuild(args.user_id, args.apply))


if __name__ == "__main__":
    main()
