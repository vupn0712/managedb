from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_host: str = Field(default="127.0.0.1", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    app_debug: bool = Field(default=True, alias="APP_DEBUG")
    mongodb_query_timeout_ms: int = Field(default=10_000, alias="MONGODB_QUERY_TIMEOUT_MS")
    max_query_limit: int = Field(default=1000, alias="MAX_QUERY_LIMIT")
    session_secret: str = Field(default="change-this-secret", alias="SESSION_SECRET")
    web_auth_username: str = Field(default="admin", alias="WEB_AUTH_USERNAME")
    web_auth_password: str = Field(default="", alias="WEB_AUTH_PASSWORD")
    web_auth_session_max_age_seconds: int = Field(
        default=43_200, alias="WEB_AUTH_SESSION_MAX_AGE_SECONDS"
    )

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    def safe_host(self) -> str:
        return self.app_host if self.app_host else "127.0.0.1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
