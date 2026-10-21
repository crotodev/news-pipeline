"""Validated startup configuration; secrets never belong in health diagnostics."""
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

RetentionDays = Annotated[int, Field(ge=1, le=3650)]
Generation = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ANALYTICS_", hide_input_in_errors=True)

    database_url: SecretStr
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_timeout_seconds: float = Field(default=3, gt=0, le=60)
    kafka_bootstrap_servers: str = "kafka:9092"
    consumer_group: str = Field(default="news-analytics-v1", min_length=1, max_length=255)
    consumer_lease_seconds: float = Field(default=30, ge=1, le=120)
    raw_topic: Generation = "raw_news"
    enriched_topic: Generation = "enriched_news"
    events_topic: Generation = "pipeline_events"
    cluster_generation: Generation = "local-1"
    checkpoint_generation: Generation = "local-1"
    retention_article_days: RetentionDays = 90
    retention_event_days: RetentionDays = 7
    retention_metrics_days: RetentionDays = 30
    retention_audit_days: RetentionDays = 180
    retention_artifact_days: RetentionDays = 7
    retention_rollup_days: RetentionDays = 365
    page_default: int = Field(default=50, ge=1, le=200)
    page_max: int = Field(default=200, ge=1, le=200)
    replay_max: int = Field(default=1000, ge=1, le=1000)
    prometheus_url: AnyHttpUrl | None = None
    auth_mode: Literal["local", "oidc"] = "local"
    session_secret: SecretStr
    oidc_issuer_url: AnyHttpUrl | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: SecretStr | None = None

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        try:
            url = make_url(value.get_secret_value())
            if url.drivername != "postgresql+psycopg" or not all((url.host, url.database, url.username)):
                raise ValueError
            if url.port is not None and not 1 <= url.port <= 65535:
                raise ValueError
        except Exception:
            raise ValueError("database_url must be a postgresql+psycopg URL with host, database and user") from None
        return value

    @field_validator("session_secret")
    @classmethod
    def validate_session_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("session_secret must have at least 32 characters")
        return value

    @field_validator("kafka_bootstrap_servers")
    @classmethod
    def validate_bootstrap_servers(cls, value: str) -> str:
        for broker in value.split(","):
            try:
                parsed = urlsplit(f"tcp://{broker}")
                if (not parsed.hostname or parsed.port is None or not 1 <= parsed.port <= 65535
                        or parsed.username or parsed.password or parsed.path or parsed.query
                        or parsed.fragment or any(char.isspace() for char in broker)):
                    raise ValueError
            except ValueError:
                raise ValueError("kafka_bootstrap_servers must contain comma-separated host:port brokers") from None
        return value

    @model_validator(mode="after")
    def validate_related_settings(self) -> "Settings":
        if len({self.raw_topic, self.enriched_topic, self.events_topic}) != 3:
            raise ValueError("consumer topics must be distinct")
        if self.page_default > self.page_max:
            raise ValueError("page_default must not exceed page_max")
        if self.auth_mode == "oidc" and not all((self.oidc_issuer_url, self.oidc_client_id, self.oidc_client_secret)):
            raise ValueError("oidc mode requires issuer URL, client ID and client secret")
        return self
