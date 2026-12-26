"""Runtime configuration. Every value comes from the environment; nothing secret has a usable default."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDERS = {"", "change-me", "changeme", "replace-me"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TUTUSEC_", env_file=None, extra="ignore")

    # Access
    access_token: str = ""
    signing_key: str = ""
    session_hours: int = 12
    cors_origins: str = "http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173"

    # Interactive API documentation. Off by default because it can be read without signing in.
    api_docs: bool = False

    # Storage
    database_url: str = "sqlite:///./data/tutusec.db"
    data_dir: Path = Path("./data")
    work_dir: Path = Path("./data/work")

    # Upload limits
    max_upload_mb: int = 200
    max_extracted_mb: int = 800
    max_file_mb: int = 100
    max_entries: int = 25_000
    max_ratio: int = 120

    # Scanners
    engine_timeout_seconds: int = 900
    engine_memory_mb: int = 3072
    semgrep_bin: str = "semgrep"
    semgrep_community_rules: Path | None = None
    osv_bin: str = "osv-scanner"
    osv_offline: bool = False
    osv_db_dir: Path = Path("./data/osv-db")
    runner_url: str = ""
    runner_site_url: str = "http://runner:8090"
    runner_secret: str = ""
    zap_url: str = ""
    zap_api_key: str = ""
    mobsf_url: str = ""
    mobsf_api_key: str = ""
    scope_proxy_url: str = ""
    # host:port entries the operator allows even though they resolve to private addresses
    allowed_private_targets: str = ""

    # AI analyst
    ai_provider: str = Field("none", pattern="^(none|anthropic|openai)$")
    ai_model: str = ""
    ai_effort: str = "medium"
    ai_timeout_seconds: int = 240

    @model_validator(mode="after")
    def _limits(self):
        if min(self.max_upload_mb, self.max_extracted_mb, self.max_file_mb, self.max_entries, self.max_ratio) <= 0:
            raise ValueError("Upload limits must be positive")
        return self

    def require_secrets(self) -> None:
        """Refuse to start with a missing or guessable credential."""
        for name in ("access_token", "signing_key"):
            value = getattr(self, name)
            if value.lower() in PLACEHOLDERS or len(value) < 24:
                raise RuntimeError(
                    f"TUTUSEC_{name.upper()} must be set to a random value of at least 24 characters. "
                    "Run scripts/setup.sh (or scripts/setup.ps1) to generate a .env file."
                )

    @property
    def cors_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip() and o.strip() != "*"]

    @property
    def private_targets(self) -> set[str]:
        return {t.strip().lower() for t in self.allowed_private_targets.split(",") if t.strip()}

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @property
    def evidence_dir(self) -> Path:
        return self.data_dir / "evidence"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.artifacts_dir, self.evidence_dir, self.work_dir):
            d.mkdir(parents=True, exist_ok=True, mode=0o700)


@lru_cache
def get_settings() -> Settings:
    return Settings()
