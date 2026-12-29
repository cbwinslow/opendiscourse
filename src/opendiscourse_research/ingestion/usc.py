"""Load the U.S. Code: the releases of the Law Revision Counsel and every yearly edition on GovInfo (1994 on).

One connector run is one edition. A file is downloaded again only when the publisher changed it, and each title is saved on its own, so a run
that stops goes on where it was. A title that fails is reported and leaves the others, and its older rows, alone.
"""

from __future__ import annotations

import zipfile
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID
from xml.etree.ElementTree import ParseError

import httpx
from psycopg import Connection
from psycopg.types.json import Jsonb

from ..db import connect
from ..files import DamagedFileError
from ..providers.uscode import Pages, Release, RemoteFile, UsCode
from ..repositories.artifacts import current_artifacts, get_current_artifact
from ..spans import span
from .bulk import ArtifactSpec, discard_partial, download
from .connector import BaseConnector, ConnectorContext
from .usc_text import Text, Title, read_edition, read_release

SOURCE_ID = "uscode"
_FAILURES = (OSError, RuntimeError, ValueError, ParseError, httpx.HTTPError, zipfile.BadZipFile)


@dataclass(frozen=True)
class Page:
    """One title to load: the bytes come from ``read``."""

    name: str
    artifact_id: UUID
    read: Callable[[], bytes]


def _sound(artifact: dict[str, Any] | None, remote: dict[str, Any]) -> bool:
    """Whether a kept file is there and has the checksum its publisher states: SHA-256, or the CRC-32 of the zip's list."""
    if artifact is None or not (path := Path(artifact["local_path"])).is_file():
        return False
    if remote.get("sha256"):
        return artifact["checksum_sha256"] == remote["sha256"]
    return path.stat().st_size == remote.get("size") and zlib.crc32(path.read_bytes()) == remote.get("crc32")


def save_title(conn: Connection[Any], edition: str, name: str, title: Title, artifact_id: UUID) -> None:
    """Replace one title of one edition; the caller commits. A text that is already known is pointed to, not stored again."""
    texts: dict[bytes, Text] = {}

    def key(one: Text) -> bytes | None:
        if not one.body:
            return None
        texts.setdefault(one.sha256, one)
        return one.sha256

    conn.execute("DELETE FROM core.usc_file WHERE (edition, file) = (%s, %s)", (edition, name))
    conn.execute("INSERT INTO core.usc_file (edition, file, current_through, units, characters, characters_kept, left_out, meta, source_artifact_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                 (edition, name, title.current_through, len(title.units), title.characters, title.kept, Jsonb(dict(title.left_out)), Jsonb(title.meta), artifact_id))
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS usc_new_unit (entry int, title text, kind text, number text, identifier text, heading text, parent int, status text, body bytea, credit bytea) ON COMMIT DELETE ROWS")
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS usc_new_note (entry int, note int, topic text, heading text, body bytea) ON COMMIT DELETE ROWS")
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS usc_new_text (sha256 bytea, body text) ON COMMIT DELETE ROWS")
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS usc_new_reference (sha256 bytea, entry int, target text, printed text) ON COMMIT DELETE ROWS")
    conn.execute("TRUNCATE usc_new_unit, usc_new_note, usc_new_text, usc_new_reference")
    with conn.cursor() as cursor:
        with cursor.copy("COPY usc_new_unit FROM STDIN") as copy:
            for entry, unit in enumerate(title.units, start=1):
                copy.write_row((entry, unit.title, unit.kind, unit.number, unit.identifier, unit.heading or None, unit.parent, unit.status, key(unit.text), key(unit.credit)))
        with cursor.copy("COPY usc_new_note FROM STDIN") as copy:
            for entry, unit in enumerate(title.units, start=1):
                for number, note in enumerate(unit.notes, start=1):
                    copy.write_row((entry, number, note.topic, note.heading or None, key(note.text)))
        with cursor.copy("COPY usc_new_text FROM STDIN") as copy:
            for sha256, one in texts.items():
                copy.write_row((sha256, one.body))
        with cursor.copy("COPY usc_new_reference FROM STDIN") as copy:
            for sha256, one in texts.items():
                for number, (target, printed) in enumerate(one.references, start=1):
                    copy.write_row((sha256, number, target, printed or None))
    for table in ("usc_new_unit", "usc_new_note", "usc_new_text", "usc_new_reference"):
        conn.execute(f"ANALYZE {table}")
    conn.execute("WITH added AS (INSERT INTO core.usc_text (sha256, body) SELECT n.sha256, n.body FROM usc_new_text n WHERE NOT EXISTS (SELECT 1 FROM core.usc_text t WHERE t.sha256 = n.sha256) "
                 "ON CONFLICT (sha256) DO NOTHING RETURNING text_id, sha256) "
                 "INSERT INTO core.usc_text_reference (text_id, entry, target, printed) SELECT a.text_id, r.entry, r.target, r.printed FROM added a JOIN usc_new_reference r USING (sha256)")
    conn.execute("INSERT INTO core.usc_unit (edition, file, entry, title, kind, number, identifier, heading, parent, status, text_id, credit_id) "
                 "SELECT %s, %s, n.entry, n.title, n.kind, n.number, n.identifier, n.heading, n.parent, n.status, b.text_id, c.text_id "
                 "FROM usc_new_unit n LEFT JOIN core.usc_text b ON b.sha256 = n.body LEFT JOIN core.usc_text c ON c.sha256 = n.credit", (edition, name))
    conn.execute("INSERT INTO core.usc_note (edition, file, entry, note, topic, heading, text_id) SELECT %s, %s, n.entry, n.note, n.topic, n.heading, b.text_id "
                 "FROM usc_new_note n LEFT JOIN core.usc_text b ON b.sha256 = n.body", (edition, name))


class UscConnector(BaseConnector):
    """One edition: a year, or a release."""

    source_id = SOURCE_ID

    def __init__(self, edition: int | Release, *, client: UsCode | None = None, downloader: Callable[..., Path] = download, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self.edition, self.client, self._download = edition, client or UsCode(), downloader
        self.name = edition.name if isinstance(edition, Release) else str(edition)
        self.report = report or (lambda _text: None)
        self.artifacts: dict[str, dict[str, Any]] = {}
        self.files: set[str] = set()
        self.only_pdf: list[str] = []
        self.failed: list[str] = []

    def run_parameters(self) -> dict[str, Any]:
        return {"edition": self.name}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self.listed = {} if isinstance(self.edition, Release) else self.client.titles(self.edition)
        return ctx

    def _keep(self, key: str, filename: str, remote: RemoteFile, stamp: dict[str, Any], held: dict[str, Any] | None) -> dict[str, Any]:
        self.report(f"{self.name}: downloading {filename}, {remote.size / 1e6:,.0f} MB")
        spec = ArtifactSpec(dataset_id=SOURCE_ID, url=remote.url, filename=filename, artifact_key=key, expected_bytes=remote.size, metadata={"remote": stamp})
        try:
            self._download(spec, overwrite=held is not None)
        except ValueError:  # the publisher replaced the file halfway: its first part must not be continued
            discard_partial(spec)
            raise
        found = get_current_artifact(key, dataset_id=SOURCE_ID)
        if found is None:
            raise RuntimeError(f"{filename} was downloaded but is not in the file register")
        return found

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        if isinstance(self.edition, Release):
            remote, key = self.client.release_zip(self.edition), f"release/{self.name}"
            stamp = {"size": remote.size, "last_modified": remote.last_modified}
            held = get_current_artifact(key, dataset_id=SOURCE_ID)
            fresh = held and (held["metadata"] or {}).get("remote") == stamp and Path(held["local_path"]).is_file()
            self.artifacts[self.name] = held if held and fresh else self._keep(key, f"xml_uscAll@{self.name}.zip", remote, stamp, held)
            return ctx
        held = current_artifacts(SOURCE_ID)
        for name, changed in sorted(self.listed.items()):
            try:
                if self._unchanged(name, changed, held):
                    continue
                pages = self.client.pages(name)
            except _FAILURES as exc:
                self.failed.append(f"{name}: {exc}")
                self.files.add(name)
                continue
            self.files.update(pages.text)
            self.only_pdf += pages.only_pdf
            for file, remote in pages.text.items():
                try:
                    self.artifacts[file] = self._page(file, remote, pages, changed, held.get(f"edition/{file}"))
                except _FAILURES as exc:
                    self.failed.append(f"{file}: {exc}")
        return ctx

    def _unchanged(self, name: str, changed: str, held: dict[str, dict[str, Any]]) -> bool:
        """Take the kept files of a title if the publisher has not touched it since and every one of them is there and sound."""
        first = next((one for key, one in sorted(held.items()) if key == f"edition/{name}" or key.startswith(f"edition/{name}-")), {})
        stamp = (first.get("metadata") or {}).get("remote", {})
        found = {file: held.get(f"edition/{file}") for file in stamp.get("files", ())}
        if stamp.get("changed") != changed or not found:
            return False
        kept = {file: one for file, one in found.items() if one and _sound(one, (one["metadata"] or {}).get("remote", {}))}
        if len(kept) < len(found):
            return False
        self.artifacts.update(kept)
        self.files.update(kept)
        self.only_pdf += stamp["only_pdf"]
        return True

    def _page(self, file: str, remote: RemoteFile, pages: Pages, changed: str, held: dict[str, Any] | None) -> dict[str, Any]:
        if held and _sound(held, {"size": remote.size, "sha256": remote.sha256, "crc32": remote.crc32}):
            return held  # another part of the publisher's package changed
        stamp = {"size": remote.size, "sha256": remote.sha256, "crc32": remote.crc32, "changed": changed, "files": sorted(pages.text), "only_pdf": list(pages.only_pdf)}
        found = self._keep(f"edition/{file}", f"{self.name}/{file}.htm", remote, stamp, held)
        if not _sound(found, stamp):
            raise ValueError("the file differs from the checksum its publisher states")
        return found

    def _pages(self) -> Iterator[Page]:
        for name, artifact in self.artifacts.items():
            path = Path(artifact["local_path"])
            if not isinstance(self.edition, Release):
                yield Page(name, artifact["artifact_id"], path.read_bytes)
                continue
            try:
                archive = zipfile.ZipFile(path)
            except zipfile.BadZipFile as exc:
                raise DamagedFileError(f"{path.name}: {exc}") from exc
            with archive:
                for member in sorted(one for one in archive.namelist() if one.endswith(".xml")):
                    yield Page(PurePosixPath(member).stem, artifact["artifact_id"], partial(archive.read, member))

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        """Save the titles that these copies of the files have not given yet."""
        run, saved, units, seen, replaced = self.start_run(), 0, 0, set(), False
        release = self.edition if isinstance(self.edition, Release) else None
        as_of: date | None = release.as_of if release else None
        with connect() as conn:
            conn.execute("INSERT INTO core.usc_edition (edition, kind, as_of, congress, files_listed, only_pdf) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (edition) DO UPDATE SET "
                         "files_listed = EXCLUDED.files_listed, only_pdf = EXCLUDED.only_pdf",
                         (self.name, "release" if release else "annual", as_of, release.congress if release else None, len(self.files), sorted(self.only_pdf)))
            conn.commit()
            held = {row["file"]: row["source_artifact_id"] for row in conn.execute("SELECT file, source_artifact_id FROM core.usc_file WHERE edition = %s", (self.name,)).fetchall()}
            for page in self._pages():
                seen.add(page.name)
                if held.get(page.name) == page.artifact_id:
                    continue
                try:
                    with span("connector", "usc read title"):
                        title = read_release(page.read()) if release else read_edition(page.read())
                    if rest := title.characters - title.kept - sum(title.left_out.values()):
                        raise ValueError(f"{rest} characters are not accounted for")
                except _FAILURES as exc:
                    self.failed.append(f"{page.name}: {exc}")
                    continue
                save_title(conn, self.name, page.name, title, page.artifact_id)
                conn.commit()
                saved, units, replaced = saved + 1, units + len(title.units), replaced or page.name in held
                self.report(f"{self.name}: {page.name} saved, {units:,} sections and other pieces")
            listed = len(seen) if release else len(self.files)
            if not self.failed:
                gone = sorted(held.keys() - seen)
                for name in gone:  # the publisher withdrew or renamed a title
                    conn.execute("DELETE FROM core.usc_file WHERE (edition, file) = (%s, %s)", (self.name, name))
                replaced = replaced or bool(gone)
            if replaced:  # texts that only the replaced titles had
                conn.execute("DELETE FROM core.usc_text t WHERE NOT EXISTS (SELECT 1 FROM core.usc_unit u WHERE u.text_id = t.text_id) AND NOT EXISTS (SELECT 1 FROM core.usc_unit u WHERE u.credit_id = t.text_id) "
                             "AND NOT EXISTS (SELECT 1 FROM core.usc_note n WHERE n.text_id = t.text_id)")
            conn.execute("UPDATE core.usc_edition SET files_listed = %s, as_of = coalesce(%s, (SELECT max(current_through) FROM core.usc_file WHERE edition = %s)) WHERE edition = %s", (listed, as_of, self.name, self.name))
            conn.commit()
            row = conn.execute("SELECT count(*) AS n FROM core.usc_file WHERE edition = %s", (self.name,)).fetchone()
            stored = row["n"] if row else 0
        complete = not self.failed and stored > 0 and stored == listed
        if not complete:
            run.mark_partial()
        run.record_count = units
        run.record_target("core.usc_file", f"edition={self.name}", inserted=saved, parsed=listed, existing=stored, rejected=len(self.failed), status="succeeded" if complete else "partial")
        self.result = {"edition": self.name, "files_listed": listed, "files_stored": stored, "files_saved": saved, "units_saved": units, "only_pdf": self.only_pdf, "failed": self.failed, "complete": complete}
        return ctx
