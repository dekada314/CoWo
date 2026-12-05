from urllib.parse import urlsplit
from uuid import UUID

from pydantic import SecretStr

from src.application.llm.contracts import (
    EmbeddingConfigurationView,
    LLMProfileUpdate,
    LLMProfileView,
    LLMProvider,
)
from src.core.settings import LLMSettings
from src.infrastructure.llm.profile_store import (
    LLMProfileStore,
    StoredLLMProfile,
)

PROVIDER_URLS = {
    LLMProvider.OPENAI: "https://api.openai.com/v1",
    LLMProvider.GEMINI: "https://generativelanguage.googleapis.com/v1beta/openai",
}


class LLMProfileService:
    def __init__(
        self,
        store: LLMProfileStore,
        settings: LLMSettings,
        embedding_dimensions: int,
    ):
        self.store = store
        self.settings = settings
        self.embedding_dimensions = embedding_dimensions

    @staticmethod
    def _secret(value: SecretStr | None) -> str | None:
        if value is None:
            return None
        return value.get_secret_value().strip() or None

    def _embedding_base_url(self) -> str:
        return (
            self.settings.embedding_base_url or self.settings.base_url
        ).rstrip("/")

    def _system_embedding_key(self) -> str | None:
        return self._secret(self.settings.embedding_api_key) or self._secret(
            self.settings.api_key
        )

    def _provider_url(
        self,
        provider: LLMProvider,
        custom_url: str | None,
    ) -> str:
        if provider in PROVIDER_URLS:
            return PROVIDER_URLS[provider]
        if provider == LLMProvider.OLLAMA:
            return self.settings.ollama_base_url.rstrip("/")
        if provider != LLMProvider.CUSTOM or not custom_url:
            raise ValueError("llm_base_url_required")
        value = custom_url.strip().rstrip("/")
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("invalid_llm_base_url")
        return value

    def _embedding_view(self) -> EmbeddingConfigurationView:
        return EmbeddingConfigurationView(
            base_url=self._embedding_base_url(),
            model=self.settings.model_embedding,
            dimensions=self.embedding_dimensions,
        )

    def _system_view(self) -> LLMProfileView:
        return LLMProfileView(
            provider=LLMProvider.SYSTEM,
            base_url=self.settings.base_url.rstrip("/"),
            analyst_model=self.settings.model_analyst,
            responder_model=(
                self.settings.model_responder or self.settings.model_analyst
            ),
            has_api_key=self._secret(self.settings.api_key) is not None,
            has_embedding_api_key=self._system_embedding_key() is not None,
            embedding=self._embedding_view(),
        )

    def _view(self, profile: StoredLLMProfile) -> LLMProfileView:
        return LLMProfileView(
            provider=profile.provider,
            base_url=self._provider_url(profile.provider, profile.base_url),
            analyst_model=profile.analyst_model,
            responder_model=profile.responder_model,
            has_api_key=profile.api_key is not None,
            has_embedding_api_key=(
                profile.embedding_api_key is not None
                or self._system_embedding_key() is not None
            ),
            embedding=self._embedding_view(),
        )

    async def get(self, user_id: UUID) -> LLMProfileView:
        profile = await self.store.get(user_id)
        return self._view(profile) if profile else self._system_view()

    async def update(
        self,
        user_id: UUID,
        data: LLMProfileUpdate,
    ) -> LLMProfileView:
        if data.provider == LLMProvider.SYSTEM:
            raise ValueError("system_provider_cannot_be_saved")
        current = await self.store.get(user_id)
        api_key = None if data.clear_api_key else self._secret(data.api_key)
        if (
            api_key is None
            and current is not None
            and current.provider == data.provider
            and not data.clear_api_key
        ):
            api_key = current.api_key
        embedding_api_key = (
            None
            if data.clear_embedding_api_key
            else self._secret(data.embedding_api_key)
        )
        if (
            embedding_api_key is None
            and current is not None
            and not data.clear_embedding_api_key
        ):
            embedding_api_key = current.embedding_api_key
        if (
            data.provider in {LLMProvider.OPENAI, LLMProvider.GEMINI}
            and not api_key
        ):
            raise ValueError("llm_api_key_required")
        if data.provider == LLMProvider.OLLAMA:
            api_key = None
        custom_url = (
            self._provider_url(data.provider, data.base_url)
            if data.provider == LLMProvider.CUSTOM
            else None
        )
        profile = StoredLLMProfile(
            provider=data.provider,
            base_url=custom_url,
            analyst_model=data.analyst_model,
            responder_model=data.responder_model,
            api_key=api_key,
            embedding_api_key=embedding_api_key,
        )
        await self.store.save(user_id, profile)
        return self._view(profile)

    async def reset(self, user_id: UUID) -> LLMProfileView:
        await self.store.delete(user_id)
        return self._system_view()

    async def resolve(self, user_id: UUID | None) -> LLMSettings:
        profile = await self.store.get(user_id) if user_id else None
        embedding_key = (
            profile.embedding_api_key if profile else None
        ) or self._system_embedding_key()
        update = {
            "embedding_base_url": self._embedding_base_url(),
            "embedding_api_key": SecretStr(embedding_key)
            if embedding_key
            else None,
        }
        if profile is not None:
            update.update(
                base_url=self._provider_url(profile.provider, profile.base_url),
                api_key=SecretStr(profile.api_key) if profile.api_key else None,
                model_analyst=profile.analyst_model,
                model_responder=profile.responder_model,
            )
        return self.settings.model_copy(update=update)
