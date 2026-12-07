from pathlib import Path

from pydantic import (
    Field,
    PostgresDsn,
    SecretStr,
    computed_field,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AUTH_POSTGRES_", env_file=ENV_FILE, extra="ignore"
    )
    host: str = "postgres"
    port: int = 5432
    user: str
    password: SecretStr
    db: str

    @computed_field
    @property
    def url(self) -> str:
        return str(
            PostgresDsn.build(
                scheme="postgresql+asyncpg",
                host=self.host,
                port=self.port,
                username=self.user,
                password=self.password.get_secret_value(),
                path=self.db,
            )
        )


class RedisSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AUTH_REDIS_", env_file=ENV_FILE, extra="ignore"
    )
    host: str = "redis"
    port: int = 6379
    db: int = 0
    password: SecretStr | None = None
    ssl: bool = False


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AUTH_", env_file=ENV_FILE, extra="ignore"
    )
    private_key_base64: SecretStr
    key_id: str = Field(min_length=1, max_length=128)
    previous_public_keys: dict[str, str] = Field(
        default_factory=dict, max_length=19
    )
    algorithm: str = "RS256"
    issuer: str = "cowo"
    audience: str = "cowo-api"
    access_ttl_minutes: int = Field(default=5, ge=1, le=1440)
    refresh_ttl_days: int = Field(default=30, ge=1, le=365)
    clock_skew_seconds: int = Field(default=5, ge=0, le=300)
    refresh_cookie_name: str = "cowo_refresh"
    refresh_cookie_path: str = "/api/v1/auth"
    cookie_secure: bool = False
    cookie_samesite: str = "strict"
    cookie_domain: str | None = None
    redis_prefix: str = "auth:refresh:"

    @model_validator(mode="after")
    def validate_security(self):
        if self.algorithm != "RS256":
            raise ValueError("only RS256 is supported")
        if self.cookie_samesite not in {"lax", "strict", "none"}:
            raise ValueError("invalid cookie samesite")
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("secure cookies are required for SameSite=None")
        return self


class LoggingSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AUTH_LOG_", env_file=ENV_FILE, extra="ignore"
    )
    level: str = "INFO"
    max_bytes: int = Field(default=10485760, ge=1024)
    backup_count: int = Field(default=5, ge=1, le=100)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
