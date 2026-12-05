from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.application.llm.service import LLMProfileService
from src.core.settings import Settings
from src.infrastructure.llm.profile_store import LLMProfileStore


class LLMProfileProvider(Provider):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings

    @provide(scope=Scope.APP)
    def llm_profiles(
        self,
        sessions: async_sessionmaker[AsyncSession],
    ) -> LLMProfileService:
        secret = (
            self.settings.llm.credential_key or self.settings.auth.secret_key
        )
        store = LLMProfileStore(sessions, secret.get_secret_value())
        return LLMProfileService(
            store,
            self.settings.llm,
            self.settings.falkordb.embedding_dim,
        )
