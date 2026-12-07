import uuid
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ingestion_service.infrastructure.database.models.base import Base

if TYPE_CHECKING:
    from ingestion_service.infrastructure.database.models.document import (
        DocumentORM,
    )


class DocumentVersionORM(Base):
    __tablename__ = "document_versions"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    s3_file_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    document: Mapped["DocumentORM"] = relationship(
        back_populates="versions",
        lazy="raise",
    )

    __table_args__ = (
        Index(
            "uq_document_versions_document_version",
            "document_id",
            "version_number",
            unique=True,
        ),
        Index("ix_document_versions_content_hash", "content_hash"),
    )
