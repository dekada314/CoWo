import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def columns():
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    ]


def upgrade():
    op.create_table(
        "documents",
        *columns(),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False, index=True),
        sa.Column("doc_name", sa.String(512), nullable=False),
        sa.Column("doc_type", sa.String(255), nullable=False),
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_table(
        "document_versions",
        *columns(),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("s3_file_key", sa.String(1024), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger()),
    )
    op.create_index(
        "uq_document_versions_document_version",
        "document_versions",
        ["document_id", "version_number"],
        unique=True,
    )
    op.create_index(
        "ix_document_versions_content_hash",
        "document_versions",
        ["content_hash"],
    )
    job_status = sa.Enum(
        "QUEUED",
        "RUNNING",
        "COMPLETED",
        "FAILED",
        "CANCELLED",
        name="job_status",
    )
    stage = sa.Enum(
        "UPLOADED",
        "EXTRACTION",
        "CHUNKING",
        "EMBEDDING",
        "INDEXING",
        "GRAPH_EXTRACTION",
        "GRAPH_INDEXING",
        name="processing_stage",
    )
    op.create_table(
        "ingestion_jobs",
        *columns(),
        sa.Column(
            "document_version_id",
            sa.Uuid(),
            sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", job_status, nullable=False),
        sa.Column("stage", stage),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("pipeline_version", sa.String(100), nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column("error_details", postgresql.JSONB()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_ingestion_jobs_status_created",
        "ingestion_jobs",
        ["status", "created_at"],
    )
    op.create_index(
        "ix_ingestion_jobs_version_created",
        "ingestion_jobs",
        ["document_version_id", "created_at"],
    )
    op.create_index(
        "ix_ingestion_jobs_document_version",
        "ingestion_jobs",
        ["document_version_id"],
    )
    op.create_table(
        "knowledge_cards",
        *columns(),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("ingestion_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_version_id",
            sa.Uuid(),
            sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("analysis", postgresql.JSONB(), nullable=False),
        sa.UniqueConstraint("job_id", name="uq_knowledge_cards_job"),
    )
    op.create_table(
        "document_uploads",
        *columns(),
        sa.Column("user_id", sa.Uuid(), nullable=False, index=True),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("ingestion_jobs.id", ondelete="SET NULL"),
            unique=True,
        ),
        sa.Column("object_key", sa.String(1024), nullable=False, unique=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(255), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalized_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "ingestion_outbox",
        *columns(),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("ingestion_jobs.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True)),
    )


def downgrade():
    for table in (
        "ingestion_outbox",
        "document_uploads",
        "knowledge_cards",
        "ingestion_jobs",
        "document_versions",
        "documents",
    ):
        op.drop_table(table)
    sa.Enum(name="processing_stage").drop(op.get_bind())
    sa.Enum(name="job_status").drop(op.get_bind())
