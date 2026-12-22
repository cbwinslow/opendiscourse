"""Build the summary tables (schema ``mart``) with dbt, using the connection the rest of the tool uses."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from psycopg.conninfo import conninfo_to_dict

from .config import PROJECT_ROOT, settings


def dbt_program() -> str:
    """The dbt installed with this project (``marts`` extra), else one on PATH."""
    found = shutil.which("dbt", path=str(Path(sys.executable).parent)) or shutil.which("dbt")
    if found is None:
        raise RuntimeError("dbt is not installed; run `uv sync --extra ingest --extra spatial --extra marts`")
    return found


def dbt_environment() -> dict[str, str]:
    """Connection variables for ``dbt/profiles.yml``.

    A DATABASE_URL with a host and password is used as it is, so there is one setting to keep right.
    Otherwise (peer authentication) the DBT_PG_* values from the shell or ``.env`` apply.
    """
    environment = {**{k: v for k, v in dotenv_values(PROJECT_ROOT / ".env").items() if v and k.startswith("DBT_")}, **os.environ}
    environment.setdefault("DBT_ALLOW_EXPERIMENTAL_ADAPTERS", "true")
    dsn = conninfo_to_dict(settings.database_url.replace("postgresql+psycopg://", "postgresql://"))
    if dsn.get("host") and dsn.get("password"):
        names = {"HOST": "host", "PORT": "port", "USER": "user", "PASSWORD": "password", "DBNAME": "dbname"}
        environment |= {f"DBT_PG_{name}": str(dsn[key]) for name, key in names.items() if dsn.get(key)}
    return environment


def with_dependents(models: list[str]) -> list[str]:
    """Add everything built on each table: replacing a table drops the views on top of it, without a warning."""
    return [name if name.endswith("+") else f"{name}+" for name in models]


def _dbt(verb: str, models: list[str]) -> int:
    command = [dbt_program(), verb, "--project-dir", "dbt", "--profiles-dir", "dbt"]
    if models:
        command += ["--select", *with_dependents(models)]
    return subprocess.run(command, cwd=PROJECT_ROOT, env=dbt_environment(), check=False).returncode


def build_marts(models: list[str]) -> int:
    """Build, then check, the summary tables. 0: all good; 1: a table was not built; 2: a check failed."""
    if _dbt("run", models) != 0:
        return 1
    return 2 if _dbt("test", models) != 0 else 0
