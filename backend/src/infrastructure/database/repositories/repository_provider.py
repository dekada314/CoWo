from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.database.repositories.chat_session_repository import (
    ChatSessionRepository,
)


class RepositoryProvider(Provider):
    @provide(scope=Scope.REQUEST)
    def chat_session_repository(
        self, session: AsyncSession
    ) -> ChatSessionRepository:
        return ChatSessionRepository(session)
