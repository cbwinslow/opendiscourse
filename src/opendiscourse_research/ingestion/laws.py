"""Load the laws as passed: every volume of the Statutes at Large (1789 on) and the laws of recent Congresses (GovInfo bulk data).

One connector run is one file. It is downloaded again only when the publisher's size or date differs, and replaced as a whole. The scanned pictures of
a volume are kept beside it and not read. A recent law stands in both collections once its volume is bound; the view ``core.public_law`` shows it once.
"""

from __future__ import annotations

import re
import zipfile
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID
from xml.etree.ElementTree import ParseError

import yaml
from psycopg import Connection
from psycopg.types.json import Jsonb

from ..db import connect
from ..files import DamagedFileError
from ..providers.govinfo import GovInfoLaws, LawPackage
from ..repositories.artifacts import get_current_artifact
from ..spans import span
from .bulk import ArtifactSpec, discard_partial, download
from .connector import BaseConnector, ConnectorContext
from .law_text import Document, LawFile, read_date, read_laws

SOURCE_ID = "govinfo.laws"
_NUMBER = re.compile(r"(\d+)")
CORRECTIONS_PATH = Path(__file__).resolve().parents[3] / "inventory" / "law_numbers.yaml"


def every_package(client: GovInfoLaws) -> Iterator[LawPackage]:
    """Every file the publisher lists, newest first."""
    for congress in reversed(client.congresses()):
        yield from client.congress(congress)
    for volume in reversed(client.volumes()):
        yield client.volume(volume)


def read_package(package: LawPackage, path: Path) -> list[tuple[str | None, LawFile]]:
    """The file itself, or every law of a zip in the order of its numbers."""
    if package.volume is not None:
        return [(None, read_laws(path.read_bytes()))]
    try:
        with zipfile.ZipFile(path) as archive:
            names = sorted((name for name in archive.namelist() if name.endswith(".xml")), key=lambda name: [int(part) for part in _NUMBER.findall(PurePosixPath(name).name)])
            return [(PurePosixPath(name).name, read_laws(archive.read(name))) for name in names]
    except zipfile.BadZipFile as exc:
        raise DamagedFileError(f"{path.name}: {exc}") from exc


def correct_numbers(file: str, parts: list[tuple[str | None, LawFile]], path: Path | None = None) -> list[str]:
    """Give the laws of a file their reviewed numbers. Returns the corrections that fit no law or several, for example since the publisher mended the file."""
    entries = [one for one in yaml.safe_load((path or CORRECTIONS_PATH).read_text(encoding="utf-8"))["corrections"] if one["file"] == file]
    documents = [document for _member, content in parts for document in content.documents]
    # Chosen before any number is changed: one law's true number can be the wrong one of another.
    chosen = [(one, [document for document in documents if document.first("type") == one["type"] and document.law_number == one["published"] and one["title_has"] in (document.first("title") or "")]) for one in entries]
    for one, fitting in chosen:
        if len(fitting) == 1:
            fitting[0].corrected_number = one["number"]
    return [f"{one['type']} {one['number']}" for one, fitting in chosen if len(fitting) != 1]


def _row(package: LawPackage, member: str | None, number: int, document: Document) -> tuple[Any, ...]:
    printed = document.first("approvedDate") or document.first("date")
    day = read_date(document.first("approvedDate")) or read_date(document.first("date"))
    congress = document.corrected_number.split("-")[0] if document.corrected_number else document.first("congress")
    citation = document.citation or (f"{package.volume} Stat. {document.page}" if package.volume is not None and document.page else None)
    return (package.name, number, member, document.kind, document.first("type"), document.law_number, document.first("docNumber"), int(congress) if congress and congress.isdigit() else None,
            document.first("session"), document.first("title"), citation, document.page, day, None if day else printed, Jsonb(document.meta))


def save_package(conn: Connection[Any], package: LawPackage, parts: list[tuple[str | None, LawFile]], artifact_id: UUID) -> int:
    """Replace one file; the caller commits. Returns the number of documents."""
    documents = [(member, one) for member, content in parts for one in content.documents]
    left_out: Counter[str] = Counter()
    for _member, content in parts:
        left_out.update(content.left_out)
    conn.execute("DELETE FROM core.law_file WHERE file = %s", (package.name,))
    conn.execute("INSERT INTO core.law_file (file, volume, congress, documents, characters, characters_kept, left_out, source_artifact_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                 (package.name, package.volume, package.congress, len(documents), sum(one.characters for _m, one in parts), sum(one.kept for _m, one in parts), Jsonb(dict(left_out)), artifact_id))
    with conn.cursor() as cursor:
        with cursor.copy("COPY core.law_document (file, document, member, kind, law_type, law_number, printed_number, congress, session, title, citation, page, document_date, date_printed, meta) FROM STDIN") as copy:
            for number, (member, document) in enumerate(documents, start=1):
                copy.write_row(_row(package, member, number, document))
        with cursor.copy("COPY core.law_piece (file, document, piece, kind, number, heading, page, body, margin_notes) FROM STDIN") as copy:
            for number, (_member, document) in enumerate(documents, start=1):
                for order, piece in enumerate(document.pieces, start=1):
                    copy.write_row((package.name, number, order, piece.kind, piece.number, piece.heading or None, piece.page, piece.body or None, piece.margin_notes or None))
        with cursor.copy("COPY core.law_reference (file, document, piece, entry, target, printed, in_margin) FROM STDIN") as copy:
            for number, (_member, document) in enumerate(documents, start=1):
                for order, piece in enumerate(document.pieces, start=1):
                    for entry, (target, printed, in_margin) in enumerate(piece.references, start=1):
                        copy.write_row((package.name, number, order, entry, target, printed or None, in_margin))
    return len(documents)


class LawsConnector(BaseConnector):
    """One file of laws."""

    source_id = SOURCE_ID

    def __init__(self, package: LawPackage, *, downloader: Callable[..., Path] = download, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self.package, self._download = package, downloader
        self.report = report or (lambda _text: None)
        self.artifact: dict[str, Any] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"file": self.package.name}

    def _keep(self, key: str, url: str, size: int, filename: str) -> dict[str, Any]:
        stamp = {"size": size, "last_modified": self.package.last_modified}
        held = get_current_artifact(key, dataset_id=SOURCE_ID)
        if held and (held["metadata"] or {}).get("remote") == stamp and Path(held["local_path"]).is_file():
            return held
        self.report(f"downloading {filename}, {size / 1e6:,.0f} MB")
        spec = ArtifactSpec(dataset_id=SOURCE_ID, url=url, filename=filename, artifact_key=key, expected_bytes=size, metadata={"remote": stamp})
        try:
            self._download(spec, overwrite=held is not None)
        except ValueError:  # the publisher replaced the file halfway: its first part must not be continued
            discard_partial(spec)
            raise
        held = get_current_artifact(key, dataset_id=SOURCE_ID)
        if held is None:
            raise RuntimeError(f"{filename} was downloaded but is not in the file register")
        return held

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        one = self.package
        self.artifact = self._keep(f"file/{one.name}", one.url, one.size, PurePosixPath(one.url).name)
        if one.pictures:
            self._keep(f"pictures/{one.name}", one.pictures[0], one.pictures[1], PurePosixPath(one.pictures[0]).name)
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        """Replace the file's rows unless this very copy is loaded."""
        run, name, artifact = self.start_run(), self.package.name, self.artifact["artifact_id"]
        with connect() as conn:
            row = conn.execute("SELECT documents FROM core.law_file WHERE file = %s AND source_artifact_id = %s", (name, artifact)).fetchone()
            saved, unused = 0, []
            if row is None:
                self.report(f"reading {name}")
                try:
                    with span("connector", "laws read file"):
                        parts = read_package(self.package, Path(self.artifact["local_path"]))
                except ParseError as exc:
                    raise DamagedFileError(f"{name}: {exc}") from exc
                rest = sum(one.characters - one.kept - sum(one.left_out.values()) for _member, one in parts)
                if rest:
                    raise ValueError(f"{name}: {rest} characters are not accounted for; nothing was changed")
                unused = correct_numbers(name, parts)
                saved = save_package(conn, self.package, parts, artifact)
                if not saved:
                    raise ValueError(f"{name}: no law was found in the file; nothing was changed")
                conn.commit()
        run.record_count = saved
        run.record_target("core.law_file", f"file={name}", inserted=saved, parsed=saved, existing=row["documents"] if row else 0, status="succeeded")
        self.result = {"file": name, "documents": saved or (row["documents"] if row else 0), "saved": bool(saved), "corrections_not_used": unused}
        return ctx
