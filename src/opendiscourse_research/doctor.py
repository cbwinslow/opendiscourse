"""Read-only environment health check (``research-db doctor``).

Gives anyone cloning OpenDiscourse a single plain-language report covering:
disk floor, PostgreSQL + PostGIS connectivity, telemetry / optional OpenTelemetry
status, API key *presence* (never values), and Linux ``od-*`` systemd units.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .config import settings
from .telemetry import log_file

DISK_FLOOR_GB = 300.0
DISK_CRITICAL_GB = 100.0
API_KEY_NAMES = (
    "CONGRESS_API_KEY",
    "DATA_GOV_API_KEY",
    "FRED_API_KEY",
    "FEC_API_KEY",
    "CENSUS_API_KEY",
    "FBI_API_KEY",
)


@dataclass(frozen=True, slots=True)
class DoctorCheck:
    """One deterministic environment check result."""

    name: str
    status: str  # "ok" | "warn" | "fail" | "skip"
    detail: str
    hint: str = ""


def _gb(byte_count: int) -> float:
    return byte_count / (1024**3)


def check_disk(path: Path | None = None) -> DoctorCheck:
    """Verify free disk space against the project's 300 GB standing floor."""
    target = path or Path(settings.data_root)
    probe = target
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        usage = shutil.disk_usage(probe)
    except OSError as exc:
        return DoctorCheck("disk", "fail", f"Could not inspect {probe}: {exc}")
    free_gb = _gb(usage.free)
    total_gb = _gb(usage.total)
    if free_gb >= DISK_FLOOR_GB:
        return DoctorCheck(
            "disk",
            "ok",
            f"{free_gb:.1f} GB free of {total_gb:.1f} GB at {probe}",
        )
    if free_gb >= DISK_CRITICAL_GB:
        return DoctorCheck(
            "disk",
            "warn",
            f"{free_gb:.1f} GB free of {total_gb:.1f} GB at {probe} (below {DISK_FLOOR_GB:.0f} GB floor)",
            hint="Pause large bulk downloads until space is reclaimed.",
        )
    return DoctorCheck(
        "disk",
        "fail",
        f"{free_gb:.1f} GB free of {total_gb:.1f} GB at {probe} (critically low)",
        hint="Free disk space before running any load.",
    )


def _repo_alembic_heads() -> tuple[str, ...] | None:
    """Return Alembic head revision IDs from ``migrations/`` when present."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    repo_root = Path(__file__).resolve().parents[2]
    ini_path = repo_root / "alembic.ini"
    if not ini_path.exists():
        return None
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(repo_root / "migrations"))
    return tuple(sorted(ScriptDirectory.from_config(cfg).get_heads()))


def check_alembic_revision(
    current_revs: tuple[str, ...] | None,
    head_revs: tuple[str, ...] | None = None,
) -> DoctorCheck:
    """Compare live database Alembic revision(s) against repository head(s)."""
    if head_revs is None:
        head_revs = _repo_alembic_heads()
    if not head_revs:
        return DoctorCheck("migrations", "skip", "No alembic.ini found in checkout.")
    if not current_revs:
        return DoctorCheck(
            "migrations",
            "warn",
            f"Database has no alembic_version rows (repo head: {', '.join(head_revs)})",
            hint="Run: uv run alembic upgrade head",
        )
    if set(current_revs) == set(head_revs):
        return DoctorCheck("migrations", "ok", f"at head ({', '.join(head_revs)})")
    return DoctorCheck(
        "migrations",
        "warn",
        f"db at {', '.join(current_revs)}, repo head is {', '.join(head_revs)}",
        hint="Run: uv run alembic upgrade head",
    )


def check_database() -> list[DoctorCheck]:
    """Check PostgreSQL connectivity, PostGIS availability, and Alembic revision."""
    import psycopg

    from .db import connect

    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT current_database() AS db, version() AS pg"
            ).fetchone()
            db_name = row["db"] if isinstance(row, dict) else row[0]
            pg_ver = str(row["pg"] if isinstance(row, dict) else row[1]).split(",")[0]
            pg_check = DoctorCheck("postgres", "ok", f"{db_name} ({pg_ver})")
            try:
                prow = conn.execute("SELECT PostGIS_Version() AS v").fetchone()
                postgis_ver = prow["v"] if isinstance(prow, dict) else prow[0]
                gis_check = DoctorCheck("postgis", "ok", str(postgis_ver))
            except psycopg.Error as exc:
                gis_check = DoctorCheck(
                    "postgis",
                    "fail",
                    f"PostGIS query failed: {type(exc).__name__}",
                    hint="Enable the PostGIS extension in the opendiscourse database.",
                )
            try:
                arows = conn.execute(
                    "SELECT version_num FROM alembic_version ORDER BY version_num"
                ).fetchall()
                current_revs = tuple(
                    str(r["version_num"] if isinstance(r, dict) else r[0])
                    for r in arows
                )
            except psycopg.Error:
                current_revs = ()
            mig_check = check_alembic_revision(current_revs)
            return [pg_check, gis_check, mig_check]
    except (OSError, psycopg.Error) as exc:
        return [
            DoctorCheck(
                "postgres",
                "fail",
                f"Cannot connect: {type(exc).__name__}: {exc}",
                hint="Start PostgreSQL or check OPENDISCOURSE_DATABASE_URL / port 5434.",
            ),
            DoctorCheck("postgis", "skip", "Skipped because PostgreSQL is unreachable."),
            DoctorCheck("migrations", "skip", "Skipped because PostgreSQL is unreachable."),
        ]


def check_telemetry() -> DoctorCheck:
    """Check JSONL telemetry log directory and optional OpenTelemetry setup."""
    target = log_file()
    otel_installed = importlib.util.find_spec("opentelemetry") is not None
    otlp_set = bool(
        os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
        or os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
    )
    parts = [f"log={target}"]
    parts.append(f"otel={'installed' if otel_installed else 'not_installed'}")
    parts.append(f"otlp_endpoint={'set' if otlp_set else 'unset'}")
    if otlp_set and not otel_installed:
        return DoctorCheck(
            "telemetry",
            "warn",
            ", ".join(parts),
            hint="Install the optional extra with: uv sync --extra otel",
        )
    return DoctorCheck("telemetry", "ok", ", ".join(parts))


def _dotenv_key_names(env_path: Path | None = None) -> set[str]:
    """Return key names from ``.env`` that have a non-empty value (never returns values)."""
    target = env_path if env_path is not None else Path.cwd() / ".env"
    names: set[str] = set()
    if not target.is_file():
        return names
    allowed = set(API_KEY_NAMES)
    for raw_line in target.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, _, value = line.partition("=")
        key = key.strip()
        if key in allowed and value.strip().strip('"').strip("'"):
            names.add(key)
    return names


def check_api_keys(
    environ: dict[str, str] | None = None,
    *,
    env_path: Path | None = None,
) -> DoctorCheck:
    """Report which API keys are set in env or ``.env`` (never prints secret values)."""
    env = os.environ if environ is None else environ
    dotenv_keys = _dotenv_key_names(env_path) if (environ is None or env_path is not None) else set()
    present = [name for name in API_KEY_NAMES if env.get(name) or name in dotenv_keys]
    missing = [name for name in API_KEY_NAMES if not env.get(name) and name not in dotenv_keys]
    detail = f"{len(present)}/{len(API_KEY_NAMES)} set"
    if present:
        detail += f" (set: {', '.join(present)})"
    if missing:
        detail += f" (unset: {', '.join(missing)})"
    status = "ok" if present else "warn"
    hint = (
        ""
        if present
        else "Set free government API keys in .env if you plan to run API connectors."
    )
    return DoctorCheck("api_keys", status, detail, hint=hint)


def check_services() -> DoctorCheck:
    """Check Linux systemd user ``od-*`` units when available."""
    if sys.platform != "linux" or shutil.which("systemctl") is None:
        return DoctorCheck(
            "services", "skip", "systemd user units are Linux-only."
        )
    try:
        result = subprocess.run(
            ["systemctl", "--user", "list-units", "od-*", "--no-legend", "--plain"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return DoctorCheck("services", "warn", f"Could not query systemctl: {exc}")
    if result.returncode != 0:
        return DoctorCheck(
            "services",
            "warn",
            f"systemctl exited {result.returncode}",
            hint="Run inside a user session with systemd --user available.",
        )
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    failed = [line.split()[0] for line in lines if len(line.split()) >= 4 and line.split()[3] == "failed"]
    active = [line.split()[0] for line in lines if len(line.split()) >= 3 and line.split()[2] == "active"]
    if failed:
        return DoctorCheck(
            "services",
            "fail",
            f"{len(failed)} failed ({', '.join(failed)}); {len(active)} active",
            hint="Inspect with: systemctl --user status <unit>",
        )
    return DoctorCheck(
        "services",
        "ok",
        f"{len(active)} active, 0 failed",
    )


def run_doctor(*, disk_path: Path | None = None) -> list[DoctorCheck]:
    """Run all read-only environment checks and return structured results."""
    checks: list[DoctorCheck] = [check_disk(disk_path)]
    checks.extend(check_database())
    checks.append(check_telemetry())
    checks.append(check_api_keys())
    checks.append(check_services())
    return checks


def format_report(checks: list[DoctorCheck], *, as_json: bool = False) -> str:
    """Format doctor results as JSON or plain-language text."""
    if as_json:
        return json.dumps(
            {
                "ok": all(c.status != "fail" for c in checks),
                "checks": [asdict(c) for c in checks],
            },
            indent=2,
        )
    lines: list[str] = []
    for c in checks:
        tag = c.status.upper().ljust(4)
        lines.append(f"[{tag}] {c.name}: {c.detail}")
        if c.hint:
            lines.append(f"       next: {c.hint}")
    return "\n".join(lines)


def doctor_exit_code(checks: list[DoctorCheck]) -> int:
    """Return 1 if any check failed, else 0."""
    return 1 if any(c.status == "fail" for c in checks) else 0


def summarize_dict(checks: list[DoctorCheck]) -> dict[str, Any]:
    """Return counts by status for callers/tests."""
    counts = {"ok": 0, "warn": 0, "fail": 0, "skip": 0}
    for c in checks:
        counts[c.status] = counts.get(c.status, 0) + 1
    return counts
