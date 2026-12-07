import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ingestion_service.infrastructure.database.models.base import Base

if TYPE_CHECKING:
    from ingestion_service.infrastructure.database.models.document_version import (
        DocumentVersionORM,
    )


class DocumentORM(Base):
    __tablename__ = "documents"

    uploaded_by: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    doc_name: Mapped[str] = mapped_column(String(512), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(255), nullable=False)
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    versions: Mapped[list["DocumentVersionORM"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        lazy="raise",
    )
