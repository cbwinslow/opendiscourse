import os
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The checkout that holds inventory/, .env and relative paths. Override with
# OPENDISCOURSE_HOME when the package is not run from its source checkout.
PROJECT_ROOT = Path(os.environ.get("OPENDISCOURSE_HOME") or Path(__file__).resolve().parents[2])


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")
    # Primary runtime: local peer-authenticated PostgreSQL 17 on the bare-metal
    # service. Docker remains an optional development fallback only.
    database_url: str = "postgresql:///opendiscourse?port=5434"
    census_api_key: str | None = None
    fred_api_key: str | None = None
    congress_api_key: str | None = None
    # Optional: BLS API v2 works unregistered at a lower daily rate limit.
    bls_api_key: str | None = Field(default=None, validation_alias=AliasChoices("bls_api_key", "bls_token"))
    # Optional: how BLS can reach whoever runs this copy, such as an email address. Only its bulk files need it, and only BLS receives it.
    bls_contact: str | None = None
    # Optional: the lobbying API answers without a key, at a lower request rate.
    lda_api_key: str | None = Field(default=None, validation_alias=AliasChoices("lda_api_key", "lda_gov_key"))
    # CourtListener (Free Law Project) REST API v4 requires a free account token.
    courtlistener_api_key: str | None = None
    # Raw artifacts belong on the large workspace partition, not alongside the
    # application checkout or Docker's default root-disk volume.
    data_root: str = "./data-lake/opendiscourse/raw"
    # Optional operator-only shortcut: a pre-existing local copy of government
    # downloads. Never required; unset means every source is fetched from its
    # official endpoint into DATA_ROOT. Env var: LEGACY_LAKE_ROOT.
    legacy_lake_root: str | None = None
    # Optional: POST command-center alert changes as JSON to this webhook URL.
    # The URL often contains a secret token, so it is never logged or stored.
    alert_webhook_url: str | None = None

    # "auto" compresses the largest tables where the server has TimescaleDB; "off" keeps ordinary tables.
    table_compression: Literal["auto", "off"] = "auto"

    # Free space, in GB, that every large load leaves on the disk of DATA_ROOT. Unset: 300 GB, or 15% of a disk under 2 TB.
    free_space_floor_gb: float | None = Field(default=None, ge=0)

    # Names of this machine's own backup scripts, comma separated: heavy work waits while one runs (calm.py).
    backup_scripts: str = ""

    @field_validator("data_root", mode="after")
    @classmethod
    def _anchor_data_root(cls, value: str, info: ValidationInfo) -> str:
        """Resolve a relative DATA_ROOT against the project root, not the caller's cwd.

        Without this the download folder silently forked whenever a command ran
        from a different directory. A blank value is an error, never the checkout.
        """
        if not value.strip():
            raise ValueError("DATA_ROOT must not be empty")
        try:
            path = Path(value.strip()).expanduser()
        except RuntimeError as exc:  # ~unknownuser
            raise ValueError(f"cannot expand DATA_ROOT {value!r}: {exc}") from exc
        return str(path if path.is_absolute() else PROJECT_ROOT / path)


settings = Settings()


def legacy_lake_path(*parts: str) -> Path | None:
    """Return a path under the optional legacy lake, or None when none is configured."""
    root = (settings.legacy_lake_root or "").strip()
    if not root:
        return None
    return Path(root).expanduser().joinpath(*parts)


def require_legacy_lake_path(*parts: str) -> Path:
    """Like :func:`legacy_lake_path` but raise an actionable error when unset."""
    path = legacy_lake_path(*parts)
    if path is None:
        raise FileNotFoundError(
            "This command reads an optional local legacy cache. Set LEGACY_LAKE_ROOT "
            "to its folder, or fetch the data from the official source instead."
        )
    return path
