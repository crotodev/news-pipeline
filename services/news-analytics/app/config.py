"""Validated startup configuration; secrets never belong in health diagnostics."""
from ipaddress import IPv4Address, IPv6Address
import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

RetentionDays = Annotated[int, Field(ge=1, le=3650)]
Generation = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")]


AlertName = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")]


class AlertDestination(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    url: SecretStr
    bearer_token: SecretStr | None = None

    @field_validator("url")
    @classmethod
    def secure_endpoint(cls, value):
        try:
            url = urlsplit(value.get_secret_value())
            if (url.scheme != "https" or not url.hostname or url.username or url.password
                    or url.query or url.fragment or any(c.isspace() for c in value.get_secret_value())
                    or url.port is not None and not 1 <= url.port <= 65535):
                raise ValueError
        except ValueError:
            raise ValueError("Alert destinations require an exact HTTPS URL") from None
        return value

    @field_validator("bearer_token")
    @classmethod
    def bounded_token(cls, value):
        if value is not None:
            token = value.get_secret_value()
            if not 1 <= len(token) <= 4096 or not all(32 < ord(c) < 127 for c in token):
                raise ValueError("Invalid alert destination credential")
        return value


class CrawlWorkerCredential(BaseModel):
    """A credential may claim/report crawl jobs only for its configured spiders."""
    model_config=ConfigDict(extra='forbid',hide_input_in_errors=True)
    token: SecretStr=Field(min_length=32,max_length=4096)
    spiders: list[Literal['cnn','foxnews','nbcnews','reuters','bbc','apnews','guardian','nytimes','washingtonpost','wsj','aljazeera','cbsnews']]=Field(min_length=1,max_length=12)

    @field_validator('token')
    @classmethod
    def safe_token(cls,value):
        if not all(32<ord(c)<127 for c in value.get_secret_value()):
            raise ValueError('Invalid worker credential')
        return value


class ImportEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    root: AlertName
    path: str = Field(min_length=1, max_length=1024)
    format: Literal["legacy", "committed"]
    kind: Literal["raw", "enriched"]


class RetentionPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_payload_days: RetentionDays | None = None
    artifacts: bool = False
    owner_id: str | None = Field(default=None, min_length=1, max_length=128)
    chunk_rows: int = Field(default=100, ge=1, le=500)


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
    analytics_timeout_ms: int = Field(default=5000, ge=100, le=60000)
    article_timeout_ms: int = Field(default=2000, ge=100, le=60000)
    fulltext_timeout_ms: int = Field(default=1500, ge=100, le=60000)
    export_timeout_ms: int = Field(default=15000, ge=100, le=120000)
    crawl_workers: dict[AlertName,CrawlWorkerCredential]=Field(default_factory=dict,max_length=32)
    import_roots: dict[AlertName, str] = Field(default_factory=dict, max_length=32)
    import_catalog: dict[AlertName, ImportEntry] = Field(default_factory=dict, max_length=200)
    import_chunk_rows: int = Field(default=100, ge=1, le=500)
    retention_policy: RetentionPolicy = Field(default_factory=RetentionPolicy)
    artifact_root: str | None = None
    export_pool_size: int = Field(default=2, ge=1, le=4)
    export_max_rows: int = Field(default=100000, ge=1, le=1000000)
    export_max_bytes: int = Field(default=16777216, ge=1024, le=268435456)
    artifact_owner_quota_bytes: int = Field(default=134217728, ge=1024)
    artifact_total_quota_bytes: int = Field(default=1073741824, ge=1024)
    export_queue_timeout_seconds: int = Field(default=86400, ge=1, le=604800)
    cursor_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    replay_max: int = Field(default=1000, ge=1, le=1000)
    collector_host: str = "127.0.0.1"
    collector_port: int = Field(default=9108, ge=1, le=65535)
    collector_timeout_seconds: float = Field(default=3, ge=.01, le=30)
    collector_interval_seconds: float = Field(default=10, ge=.1, le=300)
    collector_freshness_seconds: float = Field(default=30, ge=1, le=3600)
    collector_sources: list[Generation] = Field(default_factory=list, max_length=64)
    collector_probe_urls: dict[Literal["model_api", "ollama", "spark"], AnyHttpUrl] = Field(default_factory=dict)
    collector_model_inventory_url: AnyHttpUrl | None = None
    collector_storage_paths: dict[Literal["checkpoint_free", "parquet_free"], str] = Field(default_factory=dict)
    prometheus_url: AnyHttpUrl | None = None
    alert_destinations: dict[AlertName, AlertDestination] = Field(default_factory=dict, max_length=16)
    auth_mode: Literal["local", "oidc"] = "local"
    session_secret: SecretStr
    session_ttl_seconds: int = Field(default=28800, ge=60, le=604800)
    session_cookie_secure: bool = False
    trusted_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000", "http://localhost:8000", "http://127.0.0.1:8000"])
    login_rate_limit: int = Field(default=10, ge=1, le=100)
    login_rate_window_seconds: int = Field(default=300, ge=1, le=3600)
    login_rate_max_keys: int = Field(default=10000, ge=1, le=100000)
    oidc_issuer_url: str | None = Field(default=None, max_length=2048)
    oidc_client_id: str | None = Field(default=None, min_length=1, max_length=256, pattern=r"^[!-~]+$")
    oidc_client_secret: SecretStr | None = Field(default=None, min_length=1, max_length=2048)
    oidc_redirect_uri: str | None = Field(default=None, max_length=2048)
    oidc_group_roles: dict[Annotated[str, Field(min_length=1, max_length=128)],
                          Literal["viewer", "analyst", "operator", "admin"]] = Field(default_factory=dict, max_length=128)
    oidc_emergency_user_id: str | None = Field(default=None, min_length=1, max_length=128)
    trusted_proxy_ips: list[IPv4Address | IPv6Address] = Field(default_factory=list, max_length=64)

    @field_validator("trusted_origins")
    @classmethod
    def validate_trusted_origins(cls, value: list[str]) -> list[str]:
        if not 1 <= len(value) <= 100:
            raise ValueError("trusted_origins requires between 1 and 100 origins")
        for origin in value:
            try:
                parsed = urlsplit(origin)
                if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                        or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment
                        or "*" in origin or any(c.isspace() for c in origin)
                        or parsed.port is not None and not 1 <= parsed.port <= 65535):
                    raise ValueError
            except ValueError:
                raise ValueError("trusted_origins must contain exact HTTP(S) origins without paths") from None
        return value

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
        if self.auth_mode == "oidc":
            if not all((self.oidc_issuer_url, self.oidc_client_id, self.oidc_client_secret, self.oidc_redirect_uri)):
                raise ValueError("OIDC requires issuer, client credentials and a registered callback")
            if not self.session_cookie_secure or any(not x.startswith("https://") for x in self.trusted_origins):
                raise ValueError("OIDC requires secure cookies and HTTPS origins")
            if self.oidc_redirect_uri not in [o + "/api/v1/auth/oidc/callback" for o in self.trusted_origins]:
                raise ValueError("OIDC callback must match an exact trusted origin and callback path")
            issuer = urlsplit(self.oidc_issuer_url)
            if (issuer.scheme != "https" or not issuer.hostname or issuer.username is not None
                    or issuer.password is not None or issuer.query or issuer.fragment or issuer.port == 0
                    or not re.fullmatch(r"[!-~]+", self.oidc_issuer_url) or "\\" in self.oidc_issuer_url):
                raise ValueError("OIDC requires an exact HTTPS issuer")
        return self
