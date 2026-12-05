from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class FalkorSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KNOWLEDGE_FALKORDB_", env_file=ENV_FILE, extra="ignore"
    )
    host: str = "falkordb"
    port: int = 6379
    username: str | None = None
    password: SecretStr | None = None
    graph_name: str = "knowledge_graph_qwen35"
    max_connections: int = Field(default=10, ge=2)
    socket_timeout: int = Field(default=5, ge=1)
    embedding_dim: int = Field(default=1024, ge=1)


class BackendSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KNOWLEDGE_BACKEND_", env_file=ENV_FILE, extra="ignore"
    )
    base_url: str = "http://app:8000"
    service_token: SecretStr = Field(min_length=32)
    timeout_seconds: float = Field(default=30, gt=0)


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KNOWLEDGE_LLM_",
        env_file=ENV_FILE,
        env_ignore_empty=True,
        extra="ignore",
    )
    base_url: str = "http://host.docker.internal:11434/v1"
    api_key: SecretStr | None = None
    model_analyst: str = "llama3.2:3b"
    model_responder: str = "llama3.2:3b"
    model_embedding: str = "qwen3-embedding:0.6b"
    embedding_base_url: str | None = None
    embedding_api_key: SecretStr | None = None
    embedding_dimensions: int | None = Field(default=1024, ge=1)
    reasoning_effort: str = "none"
    seed: int | None = None
    timeout_seconds: float = Field(default=600, gt=0)
    max_concurrency: int = Field(default=1, ge=1, le=32)
    max_output_tokens: int = Field(default=2048, ge=256)
    community_output_tokens: int = Field(default=384, ge=128)
    embedding_batch_size: int = Field(default=16, ge=1, le=256)


class RetrievalSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KNOWLEDGE_RETRIEVAL_", env_file=ENV_FILE, extra="ignore"
    )
    entry_top_k: int = Field(default=5, ge=1, le=50)
    min_entry_similarity: float = Field(default=0.5, ge=0, le=1)
    max_hops: int = Field(default=2, ge=1, le=3)
    beam_width: int = Field(default=20, ge=1, le=200)
    neighbors_per_concept: int = Field(default=8, ge=1, le=50)
    max_cards: int = Field(default=8, ge=1, le=50)
    path_decay: float = Field(default=0.7, gt=0, le=1)


class NormalizationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KNOWLEDGE_NORMALIZATION_", env_file=ENV_FILE, extra="ignore"
    )
    similarity_threshold: float = Field(default=0.92, ge=0, le=1)
    candidates: int = Field(default=3, ge=1, le=20)


class ClusteringSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KNOWLEDGE_CLUSTERING_", env_file=ENV_FILE, extra="ignore"
    )
    enabled: bool = True
    max_iterations: int = Field(default=10, ge=1, le=100)
    min_community_size: int = Field(default=2, ge=2, le=1000)
    max_communities: int = Field(default=50, ge=1, le=1000)


class LoggingSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KNOWLEDGE_LOG_", env_file=ENV_FILE, extra="ignore"
    )
    level: str = "INFO"
    max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    backup_count: int = Field(default=5, ge=1, le=100)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")
    falkordb: FalkorSettings = Field(default_factory=FalkorSettings)
    backend: BackendSettings = Field(default_factory=BackendSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    normalization: NormalizationSettings = Field(
        default_factory=NormalizationSettings
    )
    clustering: ClusteringSettings = Field(default_factory=ClusteringSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
