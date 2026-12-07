import uuid

from sqlalchemy import LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.database.models.base import Base


class LLMProfileORM(Base):
    __tablename__ = "llm_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    base_url: Mapped[str | None] = mapped_column(String(500))
    analyst_model: Mapped[str] = mapped_column(String(200), nullable=False)
    responder_model: Mapped[str] = mapped_column(String(200), nullable=False)
    api_key_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    embedding_api_key_encrypted: Mapped[bytes | None] = mapped_column(
        LargeBinary
    )

    __table_args__ = (UniqueConstraint("user_id", name="uq_llm_profiles_user"),)
