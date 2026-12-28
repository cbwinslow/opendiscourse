#!/usr/bin/env python3
"""Scaffold a rule-compliant OpenDiscourse connector skeleton.

Generates the boilerplate files required for a new official government data
source without bypassing BaseConnector, provenance, or field-checklist rules:

- ``src/opendiscourse_research/providers/<module>.py``
- ``src/opendiscourse_research/repositories/<module>.py``
- ``src/opendiscourse_research/ingestion/<module>.py``
- ``inventory/fields/<source_id>.yaml``
- ``docs/datasets/<source_id>.md``
- ``tests/test_<module>.py``

Example:
    uv run python scripts/new_connector.py --source-id epa.tri --title "EPA Toxics Release Inventory" \\
        --url "https://www.epa.gov/toxics-release-inventory-tri-program" --dry-run
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

_SOURCE_ID_RE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")


def _camel(snake: str) -> str:
    return "".join(part.capitalize() for part in snake.split("_"))


def _render_files(
    *,
    source_id: str,
    title: str,
    url: str,
    license_name: str,
) -> dict[Path, str]:
    module = source_id.replace(".", "_")
    cls_prefix = _camel(module)
    slug = source_id.replace(".", "-")
    return {
        Path(f"src/opendiscourse_research/providers/{module}.py"): f'''"""HTTP client for {title} (``{source_id}``)."""

from __future__ import annotations

from pathlib import Path

import httpx

DEFAULT_URL = "{url}"


class {cls_prefix}Client:
    """Thin HTTP client for downloading official {title} files."""

    def __init__(self, *, url: str = DEFAULT_URL, timeout: float = 120.0) -> None:
        self.url = url
        self._client = httpx.Client(timeout=timeout, follow_redirects=True)

    def stream_file(self, dest: Path) -> Path:
        """Stream the publisher's file to ``dest`` atomically via a ``.part`` file."""
        tmp = dest.with_suffix(dest.suffix + ".part")
        with self._client.stream("GET", self.url) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                    fh.write(chunk)
        tmp.replace(dest)
        return dest

    def close(self) -> None:
        self._client.close()
''',
        Path(f"src/opendiscourse_research/repositories/{module}.py"): f'''"""SQL and COPY helpers for {title} (``{source_id}``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg


def _copy_rows(cur: psycopg.Cursor, table: str, cols: tuple[str, ...], rows: Iterable[tuple[Any, ...]]) -> int:
    count = 0
    with cur.copy(f"COPY {{table}} ({{', '.join(cols)}}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)
            count += 1
    return count
''',
        Path(f"src/opendiscourse_research/ingestion/{module}.py"): f'''"""{title} Connector (``{source_id}``)."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..artifact_storage import retained_path
from ..config import settings
from ..db import connect
from ..providers.{module} import {cls_prefix}Client
from ..repositories.legislation import register_artifact
from .connector import BaseConnector

SOURCE_ID = "{source_id}"
ARTIFACT_KEY = "{slug}-archive"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _default_path() -> Path:
    agency, name = SOURCE_ID.split(".", 1)
    return Path(settings.data_root) / agency / name / "{slug}.bin"


def load_{module}(
    *,
    path: Path | None = None,
    download: bool = True,
    client: {cls_prefix}Client | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Download/retain and load ``{source_id}`` with full run & artifact provenance."""
    report = progress or (lambda _msg: None)
    dest = path or _default_path()
    owns_client = client is None
    api = client or {cls_prefix}Client()
    try:
        if not dest.exists():
            if not download:
                raise FileNotFoundError(f"{title} file not found at {{dest}}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            report(f"Downloading {{api.url}}")
            api.stream_file(dest)
        checksum = _sha256_file(dest)
        final_path = retained_path(dest, checksum)
        if dest != final_path:
            if not final_path.exists():
                dest.replace(final_path)
            dest = final_path
        byte_size = dest.stat().st_size
        source_url = api.url
    finally:
        if owns_client:
            api.close()

    with connect() as conn:
        run_id = uuid4()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingest.run (run_id, dataset_id, mode, status, parameters) "
                "VALUES (%s, %s, 'backfill', 'running', '{{}}'::jsonb)",
                (run_id, SOURCE_ID),
            )
        conn.commit()
        artifact = register_artifact(
            SOURCE_ID,
            source_url,
            str(dest),
            ARTIFACT_KEY,
            status="downloaded",
            checksum_sha256=checksum,
            bytes_downloaded=byte_size,
            content_type="application/octet-stream",
            metadata={{"filename": dest.name}},
            conn=conn,
        )
        try:
            total_rows = 0  # TODO: call repositories.{module} COPY loader
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ingest.run SET status = 'succeeded', record_count = %s, finished_at = now() "
                    "WHERE run_id = %s",
                    (total_rows, run_id),
                )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ingest.run SET status = 'failed', error_message = %s, finished_at = now() "
                    "WHERE run_id = %s",
                    (str(exc), run_id),
                )
            conn.commit()
            raise

    return {{"artifact_id": str(artifact["artifact_id"]), "total_rows": total_rows}}


class {cls_prefix}Connector(BaseConnector):
    """Connector wrapper for {title}."""

    source_id = SOURCE_ID

    def run_parameters(self) -> dict[str, Any]:
        return {{"source_id": SOURCE_ID}}
''',
        Path(f"inventory/fields/{source_id}.yaml"): f'''source: {source_id}
title: {title}
publisher_url: {url}
license: {license_name}
tables: []
# Every published field must have status: typed | whole_record_only | not_stored
''',
        Path(f"docs/datasets/{source_id}.md"): f'''# {title} (`{source_id}`)

- **Source URL:** {url}
- **License:** {license_name}
- **Status:** scaffolded (needs Alembic migration, parser, publisher check in `inventory/checks.yaml`, and live load)

## Coverage & Grain

TODO: Document every year, geography, table, and column published by the agency.

## Running

```bash
uv run research-db load-{slug}
uv run research-db check-data --only {slug}-complete
```
''',
        Path(f"tests/test_{module}.py"): f'''"""Unit tests for the {title} connector (``{source_id}``)."""

from __future__ import annotations

from pathlib import Path

from opendiscourse_research.ingestion import {module}


def test_default_path_returns_path() -> None:
    path = {module}._default_path()
    assert isinstance(path, Path)
''',
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scaffold a new OpenDiscourse connector.")
    parser.add_argument("--source-id", required=True, help="Dotted source ID, e.g. epa.tri")
    parser.add_argument("--title", required=True, help="Human-readable dataset title")
    parser.add_argument("--url", required=True, help="Official publisher URL")
    parser.add_argument("--license", dest="license_name", default="US Government Public Domain")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Target repository root")
    parser.add_argument("--dry-run", action="store_true", help="Print files without writing")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    args = parser.parse_args(argv)

    if not _SOURCE_ID_RE.match(args.source_id):
        parser.error("--source-id must match '<agency>.<dataset>' (lowercase letters, digits, underscores)")

    files = _render_files(
        source_id=args.source_id,
        title=args.title,
        url=args.url,
        license_name=args.license_name,
    )
    if args.dry_run:
        for rel in sorted(files):
            print(f"[dry-run] would write {rel}")
        return 0

    for rel, content in sorted(files.items()):
        dest = args.root / rel
        if dest.exists() and not args.force:
            raise FileExistsError(f"Refusing to overwrite existing file: {dest} (pass --force to overwrite)")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        print(f"wrote {rel}")

    print("\nNext manual steps:")
    print(f"  1. Add Alembic migration for {args.source_id} and catalog.dataset row")
    print("  2. Register source in inventory/sources.yaml and completeness check in inventory/checks.yaml")
    print(f"  3. Add CLI command load-{args.source_id.replace('.', '-')} and run tests/test_field_checklists.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
