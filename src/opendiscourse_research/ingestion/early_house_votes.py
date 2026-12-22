"""How each House member voted in 1990-2002, from Voteview, joined by ICPSR and BioGuide ids.

The Clerk's own files for those years name members by last name only, and this project never matches people
by name. The roll calls, their results and totals stay the Clerk's; each one is compared with the votes added.
"""

from __future__ import annotations

import csv
import hashlib
import io
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers import voteview_votes as provider
from ..repositories import early_house_votes as repo
from ..repositories.legislation import register_artifact
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "congress.voteview"
# Voteview cast codes. A paired or announced vote was not cast, and the Clerk counts it as not voting.
POSITIONS = {
    1: ("yes", "Yea"), 2: ("not voting", "Paired Yea"), 3: ("not voting", "Announced Yea"), 4: ("not voting", "Announced Nay"),
    5: ("not voting", "Paired Nay"), 6: ("no", "Nay"), 7: ("other", "Present"), 8: ("other", "Present"), 9: ("not voting", "Not Voting"),
}
NOT_A_MEMBER = 0
MAX_DIFFERENT_SHARE = 0.02
# Members Voteview leaves out of a whole Congress. Their votes stay missing: the Clerk's file has only a last name.
# Every roll call they voted in is one vote short, so those are reported but do not count against the limit.
MISSING_MEMBERS = {101: "M000797 (Patsy Mink, seated September 1990)"}


def parse(content: bytes, congress: int) -> list[tuple[int, str, str, str]]:
    """Roll number, ICPSR, position and position in words for every vote in the file."""
    rows = []
    for line, row in enumerate(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))), start=2):
        if int(row["congress"]) != congress or row["chamber"] != "House":
            raise ValueError(f"line {line}: expected the {congress}th House, found {row['congress']} {row['chamber']}")
        code = int(float(row["cast_code"]))
        if code == NOT_A_MEMBER:
            continue
        if code not in POSITIONS:
            raise ValueError(f"line {line}: unknown cast_code {code}")
        rows.append((int(row["rollnumber"]), str(int(float(row["icpsr"]))), *POSITIONS[code]))
    if not rows:
        raise ValueError(f"the {congress}th House file holds no votes")
    return rows


class EarlyHouseVotesConnector:
    """10-stage Connector for one Congress."""

    source_id = SOURCE_ID

    def __init__(self, *, congress: int, retain_dir: Path | None = None, report: Callable[[str], None] | None = None) -> None:
        self._url = provider.votes_url(congress)
        self.congress = congress
        self.retain_dir = retain_dir or (Path(settings.data_root) / "congress" / "voteview" / "house_votes")
        self._report = report or (lambda text: None)
        self._content = b""
        self._modified = ""
        self._checksum = ""
        self._path: Path | None = None
        self._artifact_id = ""
        self._rows: list[tuple[int, str, str, str]] = []
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.artifact_urls = (self._url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        preview = storage_preview(  # files measured at about 14 MB
            [RemoteObject(url=self._url, bytes=30_000_000)], raw_path=self.retain_dir,
            stage_multiplier=0.0, database_multiplier=10.0, reserve_bytes=2 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        self._report(f"downloading the {self.congress}th House's votes")
        self._content, self._modified = provider.fetch(self.congress)
        self._checksum = hashlib.sha256(self._content).hexdigest()
        self._path = retained_path(self.retain_dir / f"H{self.congress}_votes.csv", self._checksum)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.is_file():
            self._path.write_bytes(self._content)
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        reg = register_artifact(
            SOURCE_ID, self._url, str(self._path), f"H{self.congress}_votes.csv", status="downloaded", checksum_sha256=self._checksum,
            bytes_downloaded=len(self._content), content_type="text/csv", metadata={"congress": self.congress, "last_modified": self._modified},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        self._rows = parse(self._content, self.congress)
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"congress": self.congress, "file": "house votes"})
        self._run.__enter__()
        self._report("saving and comparing with the Clerk's totals")
        with connect() as conn:
            saved = repo.save(conn, self.congress, self._rows, self._artifact_id)
            if not saved["roll_calls"]:
                raise RuntimeError("no roll call is linked to Voteview yet; run sync-votes and sync-voteview first")
            missing = MISSING_MEMBERS.get(self.congress)
            unexplained = saved["different_totals"] - (saved["one_vote_short"] if missing else 0)
            if missing:
                saved["member_missing_at_source"] = missing
            if unexplained > MAX_DIFFERENT_SHARE * saved["roll_calls"]:
                raise RuntimeError(f"too many roll calls differ from the Clerk's totals, nothing was saved: {saved}")
            conn.commit()
        self.result = {"congress": self.congress, **saved}
        self._run.record_count = saved["member_votes"]
        return ctx

    def checkpoint(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._run is None:
            return ctx
        if ctx.error or not self.result:
            exc = RuntimeError(ctx.error or "interrupted before publish finished")
            self._run.__exit__(type(exc), exc, None)
        else:
            self._run.__exit__(None, None, None)
        self._run = None
        return ctx
