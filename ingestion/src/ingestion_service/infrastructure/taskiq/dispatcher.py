import asyncio

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ingestion_service.core.settings import get_settings
from ingestion_service.domain.enums import JobStatus
from ingestion_service.infrastructure.database.models.ingestion_job import (
    IngestionJobORM,
)
from ingestion_service.infrastructure.database.models.outbox import OutboxORM
from ingestion_service.infrastructure.taskiq.broker import broker
from ingestion_service.infrastructure.taskiq.tasks import ingestion

logger = structlog.get_logger(__name__)


async def main() -> None:
    engine = create_async_engine(
        get_settings().database.url, pool_pre_ping=True
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    await broker.startup()
    try:
        while True:
            try:
                async with sessions.begin() as session:
                    expired = (
                        await session.scalars(
                            select(IngestionJobORM)
                            .where(
                                IngestionJobORM.status == JobStatus.RUNNING,
                                IngestionJobORM.lease_expires_at <= func.now(),
                            )
                            .order_by(IngestionJobORM.lease_expires_at)
                            .limit(50)
                            .with_for_update(skip_locked=True)
                        )
                    ).all()
                    for job in expired:
                        job.lease_token = None
                        job.lease_expires_at = None
                        if job.attempt >= get_settings().pipeline.max_attempts:
                            job.status = JobStatus.FAILED
                            job.finished_at = func.now()
                            job.error_message = "worker_lost_attempts_exhausted"
                        else:
                            job.status = JobStatus.QUEUED
                            session.add(OutboxORM(job_id=job.id))
                    entries = (
                        await session.scalars(
                            select(OutboxORM)
                            .where(
                                OutboxORM.published_at.is_(None),
                                OutboxORM.available_at <= func.now(),
                            )
                            .order_by(OutboxORM.created_at)
                            .limit(50)
                            .with_for_update(skip_locked=True)
                        )
                    ).all()
                    for entry in entries:
                        async with asyncio.timeout(10):
                            await ingestion.kiq(str(entry.job_id))
                        entry.published_at = func.now()
            except Exception:
                logger.exception("outbox_dispatch_failed")
            await asyncio.sleep(2)
    finally:
        await broker.shutdown()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
