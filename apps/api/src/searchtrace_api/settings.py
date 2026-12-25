"""Server settings from the environment and an optional .env file."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from searchtrace.models import CaptureMode


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="SEARCHTRACE_",
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
        populate_by_name=True,
        hide_input_in_errors=True,
    )

    exa_api_key: SecretStr | None = Field(default=None, validation_alias="EXA_API_KEY")
    database_url: str = Field(default="", repr=False)
    capture_mode: CaptureMode = "metadata"
    environment: Literal["development", "test", "production"] = "development"
    # Host names the API answers to. Protects a local server from other websites.
    allowed_hosts: Annotated[list[str], NoDecode] = ["localhost", "127.0.0.1"]
    retention_days: int | None = Field(default=None, ge=1)
    exa_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    max_body_bytes: int = Field(default=20_000_000, ge=1_000)

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _split(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(Path('.searchtrace') / 'searchtrace.db').resolve().as_posix()}"
