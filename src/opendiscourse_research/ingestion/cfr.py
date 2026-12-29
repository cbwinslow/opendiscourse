"""Load the yearly editions of the Code of Federal Regulations (GovInfo bulk data, 1996 on).

One zip a year is downloaded and kept; it is asked for again only when the publisher's size or date differs. Each volume is saved on its own,
so a run that stops goes on where it was. The volumes GovInfo lists are compared with those in the zip.
"""

from __future__ import annotations

import hashlib
import zipfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID
from xml.etree.ElementTree import ParseError

from psycopg import Connection
from psycopg.types.json import Jsonb

from ..db import connect
from ..files import DamagedFileError
from ..providers.govinfo import GovInfoCfr
from ..repositories.artifacts import get_current_artifact
from ..spans import span
from .bulk import ArtifactSpec, discard_partial, download
from .cfr_text import NAME, Volume, read_volume
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "govinfo.cfr"
KEY = ("edition", "cfr_title", "volume")


def save_volume(conn: Connection[Any], key: tuple[int, int, int], volume: Volume, artifact_id: UUID) -> None:
    """Replace one volume; a text that is already known is pointed to, not stored again."""
    conn.execute("DELETE FROM core.cfr_volume WHERE (edition, cfr_title, volume) = (%s, %s, %s)", key)
    conn.execute("INSERT INTO core.cfr_volume (edition, cfr_title, volume, revised, amended, units, characters, characters_kept, left_out, source_artifact_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                 (*key, volume.revised, volume.amended, len(volume.units), volume.characters, volume.kept, Jsonb(dict(volume.left_out)), artifact_id))
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS cfr_new (entry int, kind text, cfr_part text, number text, heading text, authority text, source_note text, reserved boolean, sha256 bytea, body text) ON COMMIT DELETE ROWS")
    conn.execute("TRUNCATE cfr_new")
    with conn.cursor() as cursor, cursor.copy("COPY cfr_new FROM STDIN") as copy:
        for entry, unit in enumerate(volume.units, start=1):
            body = unit.body or None
            copy.write_row((entry, unit.kind, unit.part, unit.number, unit.heading or None, unit.authority or None, unit.source_note or None, unit.reserved,
                            hashlib.sha256(body.encode()).digest() if body else None, body))
    conn.execute("INSERT INTO core.cfr_text (sha256, body) SELECT DISTINCT ON (n.sha256) n.sha256, n.body FROM cfr_new n WHERE n.sha256 IS NOT NULL "
                 "AND NOT EXISTS (SELECT 1 FROM core.cfr_text t WHERE t.sha256 = n.sha256) ORDER BY n.sha256 ON CONFLICT (sha256) DO NOTHING")
    conn.execute("INSERT INTO core.cfr_unit (edition, cfr_title, volume, entry, kind, cfr_part, number, heading, authority, source_note, reserved, text_id) "
                 "SELECT %s, %s, %s, n.entry, n.kind, n.cfr_part, n.number, n.heading, n.authority, n.source_note, n.reserved, t.text_id FROM cfr_new n LEFT JOIN core.cfr_text t USING (sha256)", key)


class CfrConnector(BaseConnector):
    """One yearly edition."""

    source_id = SOURCE_ID

    def __init__(self, edition: int, *, client: GovInfoCfr | None = None, downloader: Callable[..., Path] = download, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self.edition, self.client, self._download = edition, client or GovInfoCfr(), downloader
        self.report = report or (lambda _text: None)
        self.listed: frozenset[str] = frozenset()
        self.artifact: dict[str, Any] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"edition": self.edition}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        editions = self.client.editions()
        if self.edition not in editions:
            raise ValueError(f"GovInfo has the Code of Federal Regulations of {editions[0]} to {editions[-1]}, not {self.edition}")
        self.remote = self.client.zip_info(self.edition)
        self.listed = self.client.volumes(self.edition)
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        key, stamp = f"edition/{self.edition}", {"size": self.remote.size, "last_modified": self.remote.last_modified}
        held = get_current_artifact(key, dataset_id=SOURCE_ID)
        fresh = bool(held) and (held["metadata"] or {}).get("remote") == stamp and Path(held["local_path"]).is_file()
        if not fresh:
            self.report(f"downloading the edition of {self.edition}, {self.remote.size / 1e6:,.0f} MB")
            spec = ArtifactSpec(dataset_id=SOURCE_ID, url=self.remote.url, filename=f"CFR-{self.edition}.zip", artifact_key=key, expected_bytes=self.remote.size, metadata={"remote": stamp})
            try:
                self._download(spec, overwrite=held is not None)
            except ValueError:  # the publisher replaced the file halfway: its first part must not be continued
                discard_partial(spec)
                raise
            held = get_current_artifact(key, dataset_id=SOURCE_ID)
        if held is None:
            raise RuntimeError(f"the edition of {self.edition} was downloaded but is not in the file register")
        self.artifact = held
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        """Save the volumes that this copy of the zip has not given yet."""
        run, saved, units, failed, unknown, repeated = self.start_run(), 0, 0, [], [], []
        artifact = self.artifact["artifact_id"]
        try:
            archive = zipfile.ZipFile(self.artifact["local_path"])
        except zipfile.BadZipFile as exc:
            raise DamagedFileError(f"CFR-{self.edition}.zip: {exc}") from exc
        with archive, connect() as conn:
            names = {PurePosixPath(name).name: name for name in archive.namelist() if not name.endswith("/")}
            rows = conn.execute("SELECT cfr_title, volume, source_artifact_id FROM core.cfr_volume WHERE edition = %s", (self.edition,)).fetchall()
            held = {(row["cfr_title"], row["volume"]): row["source_artifact_id"] for row in rows}
            kept = set()
            for position, (short, name) in enumerate(sorted(names.items()), start=1):
                match = NAME.search(short)
                if not match or int(match[1]) != self.edition:
                    # GovInfo's edition of 1997 holds volume 7 of title 21 a second time, without its number.
                    size, body = archive.getinfo(name).file_size, archive.read(name)
                    twin = any(NAME.search(other) and archive.getinfo(path).file_size == size and archive.read(path) == body for other, path in names.items())
                    (repeated if twin else unknown).append(short)
                    continue
                place = (int(match[2]), int(match[3]))
                kept.add(place)
                if held.get(place) == artifact:
                    continue
                try:
                    with span("connector", "cfr read volume"):
                        volume = read_volume(archive.read(name))
                except (ParseError, zipfile.BadZipFile) as exc:
                    failed.append(f"{short}: {exc}")
                    continue
                if volume.characters != volume.kept + sum(volume.left_out.values()):
                    failed.append(f"{short}: {volume.characters - volume.kept - sum(volume.left_out.values())} characters are not accounted for")
                    continue
                save_volume(conn, (self.edition, *place), volume, artifact)
                conn.commit()
                saved, units = saved + 1, units + len(volume.units)
                self.report(f"{self.edition}: volume {position} of {len(names)}, {units:,} sections and other pieces")
            missing = sorted(self.listed - names.keys())
            for place in held.keys() - kept if not failed else ():  # the publisher divided a title anew
                conn.execute("DELETE FROM core.cfr_volume WHERE (edition, cfr_title, volume) = (%s, %s, %s)", (self.edition, *place))
            if held and saved:  # texts that only the replaced volumes had
                conn.execute("DELETE FROM core.cfr_text t WHERE NOT EXISTS (SELECT 1 FROM core.cfr_unit u WHERE u.text_id = t.text_id)")
            conn.commit()
            row = conn.execute("SELECT count(*) AS n FROM core.cfr_volume WHERE edition = %s", (self.edition,)).fetchone()
            stored = row["n"] if row else 0
        complete = not (failed or unknown or missing) and stored == len(names) - len(repeated)
        if not complete:
            run.mark_partial()
        run.record_count = units
        run.record_target("core.cfr_volume", f"edition={self.edition}", inserted=saved, parsed=len(self.listed - set(repeated)), existing=stored, rejected=len(failed), status="succeeded" if complete else "partial")
        self.result = {"edition": self.edition, "volumes_listed": len(self.listed), "volumes_stored": stored, "volumes_saved": saved, "units_saved": units, "failed": failed, "unknown_files": unknown, "repeated_files": repeated,
                       "listed_but_not_in_zip": missing, "complete": complete}
        return ctx
