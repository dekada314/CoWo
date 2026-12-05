from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.application.llm.contracts import LLMProvider
from src.infrastructure.database.models.llm_profile import LLMProfileORM


@dataclass(frozen=True)
class StoredLLMProfile:
    provider: LLMProvider
    base_url: str | None
    analyst_model: str
    responder_model: str
    api_key: str | None
    embedding_api_key: str | None


class LLMProfileStore:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        encryption_key: str,
    ):
        self.sessions = sessions
        self.encryption_key = encryption_key

    async def get(self, user_id: UUID) -> StoredLLMProfile | None:
        async with self.sessions() as session:
            row = (
                await session.execute(
                    select(
                        LLMProfileORM,
                        func.pgp_sym_decrypt(
                            LLMProfileORM.api_key_encrypted,
                            self.encryption_key,
                        ).label("api_key"),
                        func.pgp_sym_decrypt(
                            LLMProfileORM.embedding_api_key_encrypted,
                            self.encryption_key,
                        ).label("embedding_api_key"),
                    ).where(LLMProfileORM.user_id == user_id)
                )
            ).first()
        if row is None:
            return None
        profile, api_key, embedding_api_key = row
        return StoredLLMProfile(
            provider=LLMProvider(profile.provider),
            base_url=profile.base_url,
            analyst_model=profile.analyst_model,
            responder_model=profile.responder_model,
            api_key=api_key,
            embedding_api_key=embedding_api_key,
        )

    async def save(
        self,
        user_id: UUID,
        profile: StoredLLMProfile,
    ) -> StoredLLMProfile:
        async with self.sessions.begin() as session:
            orm = await session.scalar(
                select(LLMProfileORM)
                .where(LLMProfileORM.user_id == user_id)
                .with_for_update()
            )
            api_key_encrypted = (
                await session.scalar(
                    select(
                        func.pgp_sym_encrypt(
                            profile.api_key, self.encryption_key
                        )
                    )
                )
                if profile.api_key
                else None
            )
            embedding_api_key_encrypted = (
                await session.scalar(
                    select(
                        func.pgp_sym_encrypt(
                            profile.embedding_api_key,
                            self.encryption_key,
                        )
                    )
                )
                if profile.embedding_api_key
                else None
            )
            if orm is None:
                orm = LLMProfileORM(user_id=user_id)
                session.add(orm)
            orm.provider = profile.provider.value
            orm.base_url = profile.base_url
            orm.analyst_model = profile.analyst_model
            orm.responder_model = profile.responder_model
            orm.api_key_encrypted = api_key_encrypted
            orm.embedding_api_key_encrypted = embedding_api_key_encrypted
        return profile

    async def delete(self, user_id: UUID) -> None:
        async with self.sessions.begin() as session:
            profile = await session.scalar(
                select(LLMProfileORM)
                .where(LLMProfileORM.user_id == user_id)
                .with_for_update()
            )
            if profile is not None:
                await session.delete(profile)
