from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

ModelName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
]


class LLMProvider(StrEnum):
    SYSTEM = "system"
    OPENAI = "openai"
    GEMINI = "gemini"
    OLLAMA = "ollama"
    CUSTOM = "custom"


class LLMProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: LLMProvider
    base_url: str | None = Field(default=None, max_length=500)
    analyst_model: ModelName
    responder_model: ModelName
    api_key: SecretStr | None = None
    clear_api_key: bool = False
    embedding_api_key: SecretStr | None = None
    clear_embedding_api_key: bool = False


class EmbeddingConfigurationView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str
    model: str
    dimensions: int
    accepts_user_api_key: bool = True


class LLMProfileView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: LLMProvider
    base_url: str
    analyst_model: str
    responder_model: str
    has_api_key: bool
    has_embedding_api_key: bool
    embedding: EmbeddingConfigurationView
