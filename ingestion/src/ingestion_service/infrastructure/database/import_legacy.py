import asyncio
import os
from io import BytesIO

import asyncpg

from ingestion_service.core.settings import get_settings

TABLES = (
    (
        "documents",
        (
            "id",
            "created_at",
            "updated_at",
            "uploaded_by",
            "doc_name",
            "doc_type",
            "is_deleted",
        ),
    ),
    (
        "document_versions",
        (
            "id",
            "created_at",
            "updated_at",
            "document_id",
            "version_number",
            "s3_file_key",
            "content_hash",
            "file_size_bytes",
        ),
    ),
    (
        "ingestion_jobs",
        (
            "id",
            "created_at",
            "updated_at",
            "document_version_id",
            "status",
            "stage",
            "attempt",
            "pipeline_version",
            "error_message",
            "error_details",
            "started_at",
            "finished_at",
            "lease_token",
            "lease_expires_at",
        ),
    ),
    (
        "knowledge_cards",
        (
            "id",
            "created_at",
            "updated_at",
            "job_id",
            "document_version_id",
            "analysis",
        ),
    ),
    (
        "document_uploads",
        (
            "id",
            "created_at",
            "updated_at",
            "user_id",
            "job_id",
            "object_key",
            "filename",
            "content_type",
            "file_size_bytes",
            "content_hash",
            "expires_at",
            "finalized_at",
        ),
    ),
)


async def main() -> None:
    source_url = os.environ["INGESTION_LEGACY_DATABASE_URL"].replace(
        "postgresql+asyncpg://", "postgresql://", 1
    )
    target_url = get_settings().database.url.replace(
        "postgresql+asyncpg://", "postgresql://", 1
    )
    source = await asyncpg.connect(source_url)
    target = await asyncpg.connect(target_url)
    try:
        async with source.transaction(
            isolation="repeatable_read", readonly=True
        ):
            async with target.transaction():
                if await target.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM documents)"
                ):
                    raise RuntimeError(
                        "target_ingestion_database_must_be_empty"
                    )
                if await source.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM documents WHERE uploaded_by IS NULL)"
                ):
                    raise RuntimeError("legacy_documents_missing_owner")
                for table, columns in TABLES:
                    buffer = BytesIO()
                    await source.copy_from_query(
                        f"SELECT {', '.join(columns)} FROM {table}",
                        output=buffer,
                        format="csv",
                    )
                    buffer.seek(0)
                    await target.copy_to_table(
                        table, source=buffer, columns=columns, format="csv"
                    )
                await target.execute(
                    "UPDATE ingestion_jobs SET status = 'QUEUED', lease_token = NULL, "
                    "lease_expires_at = NULL WHERE status = 'RUNNING'"
                )
                await target.execute(
                    "INSERT INTO ingestion_outbox (id, job_id) "
                    "SELECT gen_random_uuid(), id FROM ingestion_jobs "
                    "WHERE status = 'QUEUED'"
                )
    finally:
        await source.close()
        await target.close()


if __name__ == "__main__":
    asyncio.run(main())
