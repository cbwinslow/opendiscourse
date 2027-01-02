"""Story 9.5 database contract: the BILLSTATUS Connector, download -> inventory -> ingest.

A fake origin serves small synthetic zips for Congress 998, a Congress that does not
exist, so nothing here can touch real rows. Every test starts and ends with those rows
removed. Tests in this module share one database copy.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest
from db_cluster import cloned_database
from idempotency_harness import IdempotencyCase, check_all

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect, engine
from opendiscourse_research.ingestion import billstatus, billstatus_sections
from opendiscourse_research.ingestion.billstatus import BillStatusConnector
from opendiscourse_research.ingestion.bulk import ArtifactSpec, register_local
from opendiscourse_research.ingestion.connector import Connector, run_connector
from opendiscourse_research.providers.govinfo import ZIP_URL, GovInfoNotFound, RemoteZip

CONGRESS = 998
KEY = f"BILLSTATUS-{CONGRESS}-hr.zip"
MODIFIED = "Sat, 20 Jan 2024 00:55:38 GMT"
LATER = "Sun, 21 Jan 2024 03:00:00 GMT"


# -- database ---------------------------------------------------------------
@pytest.fixture(scope="module")
def catalog_database() -> Iterator[None]:
    """Use a private copy of the migrated PostGIS template."""
    with cloned_database():
        sync_inventory()
        try:
            yield
        finally:
            _remove_rows()


_BILL_IDS = "(SELECT bill_id FROM core.bill WHERE jurisdiction = 'us' AND legislative_session = '998')"


PROMOTED = (
    "bill_source_record",
    "bill_summary",
    "bill_law",
    "bill_related_bill",
    "bill_amendment",
    "bill_cbo_cost_estimate",
)
_PROMOTED_DELETES = tuple(f"DELETE FROM core.{t} WHERE bill_id IN {_BILL_IDS}" for t in PROMOTED)


def _remove_rows() -> None:
    """Delete everything Congress 998 created, children before parents."""
    with connect() as conn:
        for statement in (
            f"DELETE FROM core.bill_document WHERE bill_id IN {_BILL_IDS}",
            *_PROMOTED_DELETES,
            "DELETE FROM core.amendment_action WHERE amendment_congress = 998",
            "DELETE FROM core.amendment_cosponsor WHERE amendment_congress = 998",
            f"DELETE FROM core.bill_action WHERE bill_id IN {_BILL_IDS}",
            f"DELETE FROM core.bill_sponsorship WHERE bill_id IN {_BILL_IDS}",
            f"DELETE FROM core.bill_committee WHERE bill_id IN {_BILL_IDS}",
            f"DELETE FROM core.bill_subject WHERE bill_id IN {_BILL_IDS}",
            f"DELETE FROM core.bill_identifier WHERE bill_id IN {_BILL_IDS}",
            "DELETE FROM core.bill WHERE jurisdiction = 'us' AND legislative_session = '998'",
            "DELETE FROM core.document WHERE canonical_url LIKE '%BILLS-998%'",
            "DELETE FROM core.legislative_session WHERE identifier = '998'",
            (
                "DELETE FROM ingest.run_target WHERE run_id IN (SELECT run_id FROM ingest.run "
                "WHERE dataset_id = 'congress.govinfo_billstatus' AND (parameters->'congresses' @> '[998]' "
                "OR parameters->'congresses' @> '[500]'))"
            ),
            (
                "DELETE FROM ingest.run WHERE dataset_id = 'congress.govinfo_billstatus' "
                "AND (parameters->'congresses' @> '[998]' OR parameters->'congresses' @> '[500]')"
            ),
            "DELETE FROM ingest.artifact WHERE artifact_key LIKE 'BILLSTATUS-998-%'",
        ):
            conn.execute(statement)
        conn.commit()


@pytest.fixture(autouse=True)
def _clean(catalog_database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "lake" / "raw"))
    _remove_rows()
    yield
    _remove_rows()


def _one(sql: str, *params: object):
    with connect() as conn:
        row = conn.execute(sql, params).fetchone()
    assert row is not None
    return next(iter(row.values()))


def _rows(sql: str, *params: object) -> list[tuple]:
    with connect() as conn:
        return [tuple(r.values()) for r in conn.execute(sql, params).fetchall()]


# -- synthetic origin ---------------------------------------------------------
def _bill_xml(
    number: int,
    *,
    actions: int = 2,
    congress: int = CONGRESS,
    title: str | None = None,
    summary: str = "Summary",
) -> str:
    items = "".join(
        f"<item><actionDate>2024-01-{a + 1:02d}</actionDate><text>Action {a + 1} on {number}</text>"
        f"<type>Floor</type><actionCode>H{a}</actionCode></item>"
        for a in range(actions)
    )
    return f"""<?xml version="1.0" encoding="utf-8"?>
<billStatus><version>3.0.0</version><bill>
  <number>{number}</number><type>HR</type><congress>{congress}</congress>
  <introducedDate>2024-01-01</introducedDate>
  <title>{title or f"A bill numbered {number}"}</title>
  <committees><item><systemCode>hsii00</systemCode><name>Natural Resources</name>
    <chamber>House</chamber><type>Standing</type></item></committees>
  <actions>{items}</actions>
  <sponsors><item><bioguideId>T998001</bioguideId><fullName>Rep. Test</fullName>
    <party>D</party><state>XX</state><district>1</district></item></sponsors>
  <cosponsors><item><bioguideId>T998002</bioguideId><fullName>Rep. Two</fullName>
    <sponsorshipDate>2024-01-02</sponsorshipDate><isOriginalCosponsor>N</isOriginalCosponsor></item></cosponsors>
  <policyArea><name>Environmental Protection</name></policyArea>
  <subjects><legislativeSubjects><item><name>Oversight</name></item></legislativeSubjects></subjects>
  <textVersions><item><type>Introduced in House</type><date>2024-01-01T05:00:00Z</date>
    <formats><item><url>https://www.govinfo.gov/content/pkg/BILLS-998hr{number}ih/xml/BILLS-998hr{number}ih.xml</url></item></formats>
  </item></textVersions>
  <latestAction><actionDate>2024-01-02</actionDate><text>Latest on {number}</text></latestAction>
  <summaries>
    <summary><versionCode>00</versionCode><actionDate>2024-01-01</actionDate>
      <actionDesc>Introduced in House</actionDesc><updateDate>2024-01-03T05:00:00Z</updateDate>
      <text><![CDATA[ <p>{summary} of {number}</p> ]]></text></summary>
    <summary><versionCode>49</versionCode><actionDate>2024-01-04</actionDate>
      <actionDesc>Reported to House</actionDesc><updateDate>2024-01-05T05:00:00Z</updateDate>
      <cdata><text><![CDATA[<p>Second {summary} of {number}</p>]]></text></cdata></summary>
  </summaries>
  <laws><item><type>Public Law</type><number>998-{number}</number></item></laws>
  <relatedBills><item><congress>998</congress><number>{number + 100}</number><type>HR</type>
    <title>Related to {number}</title>
    <latestAction><actionDate>2024-01-05</actionDate><text>Referred to committee</text></latestAction>
    <relationshipDetails><item><type>Identical bill</type><identifiedBy>CRS</identifiedBy></item></relationshipDetails>
  </item></relatedBills>
  <amendments><amendment><number>{number + 500}</number><congress>998</congress><type>HAMDT</type>
    <chamber>House of Representatives</chamber><purpose>Purpose {number}</purpose>
    <submittedDate>2024-01-06T05:00:00Z</submittedDate><updateDate>2024-01-07T05:00:00Z</updateDate>
    <sponsors><item><bioguideId>T998001</bioguideId><fullName>Rep. Test</fullName></item></sponsors>
    <latestAction><actionDate>2024-01-06</actionDate><text>Amendment offered</text></latestAction>
    <actions><count>2</count><actions>
      <item><actionDate>2024-01-06</actionDate><actionTime>10:44:04</actionTime><text>Agreed to</text><type>Floor</type><actionCode>H32111</actionCode>
        <recordedVotes><recordedVote><rollNumber>{number}</rollNumber><chamber>House</chamber><congress>998</congress>
          <date>2024-01-06T15:44:04Z</date><sessionNumber>1</sessionNumber></recordedVote></recordedVotes></item>
      <item><actionDate>2024-01-06</actionDate><type>Floor</type><committees><item><systemCode>hsii00</systemCode></item></committees></item>
    </actions></actions>
    <cosponsors><count>1</count><item><bioguideId>T998002</bioguideId><fullName>Rep. Two</fullName><party>D</party><state>XX</state>
      <sponsorshipDate>2024-01-06</sponsorshipDate><isOriginalCosponsor>True</isOriginalCosponsor></item></cosponsors>
  </amendment></amendments>
  <cboCostEstimates><item><title>CBO estimate {number}</title><pubDate>2024-02-01T05:00:00Z</pubDate>
    <url>https://www.cbo.gov/publication/{number}</url><description>CBO description {number}</description>
  </item></cboCostEstimates>
  <futureField><nested>nothing models this yet</nested></futureField>
</bill></billStatus>"""


def _zip(members: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for name, content in members.items():
            bundle.writestr(name, content)
    return buffer.getvalue()


def _members(numbers: range | list[int], **kwargs) -> dict[str, str]:
    return {f"BILLSTATUS-{CONGRESS}hr{n}.xml": _bill_xml(n, **kwargs) for n in numbers}


class FakeOrigin:
    """Stands in for GovInfo: HEAD, manifest, and the download itself."""

    def __init__(self, tmp: Path, members: dict[str, str]) -> None:
        self.tmp = tmp
        self.downloads: list[str] = []
        self.truncate = False
        self.extra_manifest: set[str] = set()
        self.absent: set[str] = set()
        self.publish(members)

    def publish(self, members: dict[str, str], modified: str = MODIFIED) -> None:
        self.members = members
        self.data = _zip(members)
        self.modified = modified

    # GovInfoBillStatus surface
    def congresses(self) -> list[int]:
        return [CONGRESS]

    def zip_info(self, congress: int, bill_type: str) -> RemoteZip:
        if bill_type in self.absent:
            raise GovInfoNotFound(f"{bill_type}: 404")
        return RemoteZip(
            congress,
            bill_type,
            ZIP_URL.format(congress=congress, bill_type=bill_type),
            len(self.data),
            self.modified,
        )

    def manifest_xml(self, congress: int, bill_type: str) -> frozenset[str]:
        return frozenset(self.members) | self.extra_manifest

    # Downloader surface (what bulk.download does, without HTTP)
    def download(self, spec: ArtifactSpec, *, overwrite: bool = False) -> Path:
        self.downloads.append(spec.artifact_key)
        source = self.tmp / f"{spec.artifact_key}.src"
        source.write_bytes(self.data[:-5] if self.truncate else self.data)
        return register_local(spec, source)


@pytest.fixture
def origin(tmp_path: Path) -> FakeOrigin:
    return FakeOrigin(tmp_path, _members(range(1, 4)))


def _sync(origin: FakeOrigin, **kwargs) -> BillStatusConnector:
    connector = BillStatusConnector(
        [CONGRESS],
        ("hr",),
        govinfo=origin,  # type: ignore[arg-type]
        downloader=origin.download,
        sleep=lambda _s: None,
        **kwargs,
    )
    run_connector(connector)
    return connector


def _run_status(congress: int = CONGRESS) -> tuple[str, str | None]:
    row = _rows(
        "SELECT status, code_version FROM ingest.run WHERE dataset_id = 'congress.govinfo_billstatus' "
        "AND parameters->'congresses' @> %s::jsonb ORDER BY started_at DESC LIMIT 1",
        f"[{congress}]",
    )
    return row[0]


def _artifact() -> dict:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM ingest.artifact WHERE artifact_key = %s ORDER BY artifact_version DESC LIMIT 1",
            (KEY,),
        ).fetchone()


def _bills() -> int:
    return _one("SELECT count(*) AS n FROM core.bill WHERE legislative_session = '998'")


# -- the workflow -------------------------------------------------------------
def test_billstatus_connector_satisfies_the_connector_protocol() -> None:
    assert isinstance(BillStatusConnector(), Connector)


def test_first_sync_downloads_inventories_and_loads_with_evidence(origin: FakeOrigin) -> None:
    connector = _sync(origin)

    assert origin.downloads == [KEY]
    assert connector.result["downloaded"] == 1 and connector.result["bills_loaded"] == 3
    assert connector.result["partial"] is False
    artifact = _artifact()
    assert artifact["status"] == "loaded" and artifact["artifact_version"] == 1
    assert artifact["checksum_sha256"] == hashlib.sha256(origin.data).hexdigest()
    assert artifact["remote_url"] == ZIP_URL.format(congress=CONGRESS, bill_type="hr")
    assert artifact["metadata"]["remote_size"] == len(origin.data)
    assert artifact["metadata"]["remote_last_modified"] == MODIFIED
    assert artifact["metadata"]["coverage"]["status"] == "complete"
    assert Path(artifact["local_path"]).is_file() and str(settings.data_root) in artifact["local_path"]
    # every fact resolves to the run and the artifact
    assert _one(
        "SELECT count(*) AS n FROM core.bill_action a JOIN core.bill b USING (bill_id) "
        "WHERE b.legislative_session = '998' AND a.source_artifact_id = %s",
        artifact["artifact_id"],
    ) == 6
    assert _one("SELECT count(*) AS n FROM core.bill_sponsorship s JOIN core.bill b USING (bill_id) "
                "WHERE b.legislative_session = '998'") == 6
    status, code_version = _run_status()
    assert status == "succeeded" and code_version
    targets = _rows(
        "SELECT t.target, t.coverage_key, t.rows_inserted, t.status FROM ingest.run_target t JOIN ingest.run r USING (run_id) "
        "WHERE r.dataset_id = 'congress.govinfo_billstatus' AND r.parameters->'congresses' @> '[998]' ORDER BY 1"
    )
    assert targets == [
        ("core.bill", "congress=998", 3, "succeeded"),
        ("core.bill_action", "congress=998", 6, "succeeded"),
    ]


def test_unchanged_rerun_makes_no_download_and_no_change(origin: FakeOrigin) -> None:
    _sync(origin)
    connector = _sync(origin)

    assert origin.downloads == [KEY]  # only the first run fetched bytes
    assert connector.result["reused"] == 1 and connector.result["bills_loaded"] == 0
    assert connector.result["items"][0]["already_loaded"] == 3
    assert _one("SELECT count(*) AS n FROM ingest.artifact WHERE artifact_key = %s", KEY) == 1
    assert _count("bill_cbo_cost_estimate") == 3


def test_download_only_registers_bytes_and_a_later_sync_loads_without_refetching(
    origin: FakeOrigin,
) -> None:
    _sync(origin, download_only=True)
    assert _bills() == 0 and _artifact()["status"] == "downloaded"

    _sync(origin)
    assert origin.downloads == [KEY] and _bills() == 3 and _artifact()["status"] == "loaded"


def test_changed_origin_appends_a_version_and_replaces_the_old_rows(origin: FakeOrigin) -> None:
    _sync(origin)
    first = _artifact()
    origin.publish({**_members(range(1, 4)), **_members([1], actions=3), **_members([4])}, LATER)

    connector = _sync(origin)

    assert origin.downloads == [KEY, KEY]
    item = connector.result["items"][0]
    assert item["action"] == "download" and item["reason"] == "changed at the origin"
    second = _artifact()
    assert second["artifact_version"] == 2 and second["artifact_id"] != first["artifact_id"]
    assert _bills() == 4
    # bill 1 now has 3 actions, the others 2: no duplicates from the older version
    assert _one("SELECT count(*) AS n FROM core.bill_action a JOIN core.bill b USING (bill_id) "
                "WHERE b.legislative_session = '998'") == 3 + 2 + 2 + 2
    for table in ("bill_action", "bill_sponsorship", "bill_committee", "bill_subject", *PROMOTED):
        assert _one(f"SELECT count(*) AS n FROM core.{table} WHERE source_artifact_id = %s",
                    first["artifact_id"]) == 0, table
    assert connector.result["superseded_rows_replaced"] > 0
    # the older version's bytes are evidence and stay registered and on disk
    assert _one("SELECT count(*) AS n FROM ingest.artifact WHERE artifact_id = %s", first["artifact_id"]) == 1
    assert Path(first["local_path"]).is_file()


def test_registry_row_with_no_recorded_origin_state_is_verified_by_download(
    origin: FakeOrigin, tmp_path: Path
) -> None:
    """An artifact this Connector did not write is re-verified against the origin, not trusted."""
    legacy = tmp_path / "legacy.zip"
    legacy.write_bytes(origin.data)
    register_local(
        ArtifactSpec("congress.govinfo_billstatus", KEY, "https://old.example/x.zip", f"{CONGRESS}/{KEY}"),
        legacy,
    )

    connector = _sync(origin)

    item = connector.result["items"][0]
    assert item["action"] == "download" and item["reason"] == "not yet verified against the origin"
    artifact = _artifact()
    assert artifact["artifact_version"] == 1  # same bytes: the same version, now origin-stamped
    assert artifact["metadata"]["remote_size"] == len(origin.data)
    assert _bills() == 3


def test_a_file_that_changes_while_it_is_fetched_is_fetched_again(
    origin: FakeOrigin, monkeypatch: pytest.MonkeyPatch
) -> None:
    download = origin.download

    def changed_on_the_way(spec: ArtifactSpec, *, overwrite: bool = False) -> Path:
        if not origin.downloads:  # GovInfo rebuilds the zip after it stated its size
            origin.publish({**origin.members, "README.txt": "new"}, "Tue, 01 Dec 2026 00:00:00 GMT")
        return download(spec, overwrite=overwrite)

    monkeypatch.setattr(origin, "download", changed_on_the_way)
    connector = _sync(origin)
    assert len(origin.downloads) == 2
    assert _bills() == 3
    assert connector.result["items"][0]["action"] == "download"


def test_refetched_bytes_of_a_wrong_size_are_never_ingested(origin: FakeOrigin) -> None:
    origin.truncate = True
    with pytest.raises(RuntimeError, match="reports"):
        _sync(origin)
    assert _bills() == 0
    assert _run_status()[0] == "failed"
    # a later run sees the retained file's size disagree with the origin and fetches it again
    origin.truncate = False
    connector = _sync(origin)
    assert connector.result["items"][0]["reason"] == "retained size differs from the origin"
    assert _bills() == 3


def test_manifest_disagreement_loads_but_reports_the_run_partial(origin: FakeOrigin) -> None:
    origin.extra_manifest = {"BILLSTATUS-998hr99.xml"}  # GovInfo lists a bill the zip lacks
    connector = _sync(origin)

    assert connector.result["partial"] is True
    assert connector.result["incomplete_zips"][0]["missing"] == 1
    assert _bills() == 3
    assert _run_status()[0] == "partial"
    assert _artifact()["metadata"]["coverage"]["status"] == "partial"
    partial_target = _rows(
        "SELECT status FROM ingest.run_target WHERE target = 'core.bill' AND coverage_key = 'congress=998'"
    )
    assert partial_target == [("partial",)]


def test_a_malformed_member_is_skipped_reported_and_keeps_the_zip_unfinished(
    origin: FakeOrigin,
) -> None:
    origin.publish({**_members(range(1, 4)), f"BILLSTATUS-{CONGRESS}hr9.xml": "<billStatus><bill>"})
    connector = _sync(origin)

    assert _bills() == 3
    assert connector.result["malformed_members"] == {KEY: [f"BILLSTATUS-{CONGRESS}hr9.xml"]}
    assert connector.result["partial"] is True and _run_status()[0] == "partial"
    assert _artifact()["status"] == "downloaded"  # never claimed as loaded while a member failed


def test_xml_that_contradicts_its_file_name_is_skipped_and_reported(origin: FakeOrigin) -> None:
    """One untrustworthy member must not block 170K others, and must never be written."""
    origin.publish({**_members(range(1, 4)), f"BILLSTATUS-{CONGRESS}hr7.xml": _bill_xml(8)})
    connector = _sync(origin)

    assert _bills() == 3
    assert _one("SELECT count(*) AS n FROM core.bill WHERE bill_number IN ('7', '8') "
                "AND legislative_session = '998'") == 0
    assert connector.result["malformed_members"] == {KEY: [f"BILLSTATUS-{CONGRESS}hr7.xml"]}
    assert "not the bill its name promises" in connector.result["problems"][0]
    assert connector.result["partial"] is True and _run_status()[0] == "partial"
    assert _artifact()["status"] == "downloaded"


def test_a_type_govinfo_does_not_publish_is_reported_not_fatal(origin: FakeOrigin) -> None:
    origin.absent = {"s"}
    connector = BillStatusConnector(
        [CONGRESS],
        ("hr", "s"),
        govinfo=origin,  # type: ignore[arg-type]
        downloader=origin.download,
        sleep=lambda _s: None,
    )
    run_connector(connector)

    assert connector.result["zips"] == 1 and _bills() == 3
    assert connector.result["not_published"] == ["BILLSTATUS-998-s.zip"]
    assert connector.result["partial"] is False and _run_status()[0] == "succeeded"


def test_nothing_published_at_all_is_an_error(origin: FakeOrigin) -> None:
    origin.absent = {"hr"}
    with pytest.raises(RuntimeError, match="publishes none"):
        _sync(origin)
    assert _run_status()[0] == "failed" and origin.downloads == []


def test_a_member_from_another_congress_is_refused_before_any_write(origin: FakeOrigin) -> None:
    origin.publish({**_members(range(1, 4)), "BILLSTATUS-997hr1.xml": _bill_xml(1, congress=997)})
    with pytest.raises(ValueError, match="unexpected member"):
        _sync(origin)
    assert _bills() == 0 and _one("SELECT count(*) AS n FROM core.legislative_session WHERE identifier = '998'") == 0


def test_an_empty_zip_is_refused(origin: FakeOrigin) -> None:
    origin.publish({"readme.txt": "nothing here"})
    with pytest.raises(ValueError, match="no BILLSTATUS XML"):
        _sync(origin)


def test_a_congress_govinfo_does_not_publish_is_an_error() -> None:
    class Nothing:
        def congresses(self) -> list[int]:
            return [108, 109]

    connector = BillStatusConnector([500], ("hr",), govinfo=Nothing())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="not \\[500\\]"):
        run_connector(connector)
    assert _run_status(500)[0] == "failed"


@pytest.mark.parametrize("listed", [False, True])
def test_a_new_congress_without_files_succeeds_and_is_named(
    origin: FakeOrigin, monkeypatch: pytest.MonkeyPatch, listed: bool
) -> None:
    """GovInfo first has no folder for a new Congress, then perhaps an empty one: neither is a failure."""
    monkeypatch.setattr("opendiscourse_research.ingestion.billstatus.may_be_unpublished", lambda c: c == CONGRESS)
    monkeypatch.setattr(origin, "congresses", lambda: [997, CONGRESS] if listed else [997])
    origin.absent = {"hr"}
    connector = _sync(origin)
    assert connector.result["not_published_yet"] == [CONGRESS]
    assert connector.result["zips"] == 0 and connector.result["partial"] is False
    assert origin.downloads == [] and _bills() == 0


def test_an_interrupt_mid_load_still_closes_the_run_as_failed(origin: FakeOrigin) -> None:
    with _die_on_save(2, error=KeyboardInterrupt), pytest.raises(KeyboardInterrupt):
        _sync(origin)
    assert _run_status()[0] == "failed"
    assert _bills() == 0  # the interrupted batch was rolled back
    _sync(origin)  # and the rerun completes from the registered bytes
    assert _bills() == 3 and origin.downloads == [KEY]


def test_a_killed_load_leaves_its_committed_work_in_the_ledger_and_the_rerun_replaces_it(
    tmp_path: Path,
) -> None:
    origin = FakeOrigin(tmp_path, _members(range(1, 6)))
    with _die_on_save(3), pytest.raises(RuntimeError, match="killed"):
        _sync(origin, batch_size=2)  # the first batch of two bills committed, the second did not

    assert _run_status()[0] == "failed" and _bills() == 2
    ledger = _rows(
        "SELECT t.status, t.rows_inserted, t.rows_skipped FROM ingest.run_target t "
        "JOIN ingest.run r USING (run_id) WHERE r.parameters->'congresses' @> '[998]' "
        "AND t.target = 'core.bill'"
    )
    assert ledger == [("partial", 2, 0)]  # what the failed run really wrote

    _sync(origin, batch_size=2)
    view = _rows(
        "SELECT status, rows_inserted, rows_skipped FROM ingest.loaded_coverage "
        "WHERE dataset_id = 'congress.govinfo_billstatus' AND coverage_key = 'congress=998' "
        "AND target = 'core.bill'"
    )
    assert view == [("succeeded", 3, 2)]  # the rerun wrote the other 3 and skipped the first 2


def test_a_second_sync_while_one_is_running_is_refused(origin: FakeOrigin) -> None:
    holder = connect()
    holder.autocommit = True
    holder.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (billstatus.LOCK_KEY,))
    try:
        with pytest.raises(RuntimeError, match="another sync-billstatus"):
            _sync(origin)
    finally:
        holder.close()
    assert origin.downloads == [] and _bills() == 0
    _sync(origin)  # once the holder is gone the lock is free again
    assert _bills() == 3


def test_a_finished_sync_releases_its_lock_even_when_it_fails(origin: FakeOrigin) -> None:
    origin.truncate = True
    with pytest.raises(RuntimeError, match="reports"):
        _sync(origin)
    origin.truncate = False
    _sync(origin)  # would raise "another sync-billstatus" if the failed run kept the lock
    assert _bills() == 3


def test_only_strictly_older_versions_are_superseded(origin: FakeOrigin) -> None:
    from opendiscourse_research.repositories.billstatus import superseded_artifact_ids

    _sync(origin)
    first = _artifact()
    origin.publish(_members(range(1, 5)), LATER)
    _sync(origin)
    second = _artifact()
    with connect() as conn:
        assert superseded_artifact_ids(conn, second["artifact_id"]) == [first["artifact_id"]]
        assert superseded_artifact_ids(conn, first["artifact_id"]) == []  # never a newer one


def test_capacity_gate_stops_before_any_download(origin: FakeOrigin) -> None:
    refusal = {
        "approved": False,
        "reason": "insufficient capacity",
        "path": "/x",
        "peak_required_bytes": 10,
        "filesystem_free_bytes": 1,
    }
    with (
        patch.object(billstatus, "storage_preview", return_value=refusal),
        pytest.raises(RuntimeError, match="capacity gate"),
    ):
        _sync(origin)
    assert origin.downloads == [] and _bills() == 0


def test_retained_bytes_are_never_overwritten_by_a_refresh(origin: FakeOrigin) -> None:
    _sync(origin)
    first_path = Path(_artifact()["local_path"])
    before = first_path.read_bytes()
    origin.publish(_members(range(1, 6)), LATER)
    _sync(origin)
    assert first_path.read_bytes() == before


# -- Story 9.5b: lossless record and promoted sections ---------------------------
def _count(table: str) -> int:
    return _one(
        f"SELECT count(*) AS n FROM core.{table} t JOIN core.bill b USING (bill_id) "
        "WHERE b.legislative_session = '998'"
    )


def test_a_law_named_by_mistake_is_not_linked_but_stays_in_the_record(origin: FakeOrigin, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(billstatus_sections, "_law_errors", lambda: frozenset({("998/hr/2", "998-2")}))
    _sync(origin)
    assert _rows(
        "SELECT b.bill_number, l.law_number FROM core.bill_law l JOIN core.bill b USING (bill_id) "
        "WHERE b.legislative_session = '998' ORDER BY 1"
    ) == [("1", "998-1"), ("3", "998-3")]
    assert _one(
        "SELECT r.record #>> '{bill,laws,item,0,number}' AS v FROM core.bill_source_record r "
        "JOIN core.bill b USING (bill_id) WHERE b.bill_number = '2' AND b.legislative_session = '998'"
    ) == "998-2"


def test_first_sync_stores_the_whole_record_and_promotes_the_sections(origin: FakeOrigin) -> None:
    from xml.etree import ElementTree

    from opendiscourse_research.ingestion.billstatus_record import (
        record_problems,
        xml_to_record,
    )

    _sync(origin)
    artifact = _artifact()

    assert _count("bill_source_record") == 3
    rows = _rows(
        "SELECT r.source_member, r.record, r.source_artifact_id FROM core.bill_source_record r "
        "JOIN core.bill b USING (bill_id) WHERE b.legislative_session = '998' ORDER BY 1"
    )
    for member, record, artifact_id in rows:
        root = ElementTree.fromstring(origin.members[member])
        assert record == xml_to_record(root)  # the row is exactly the file, as JSON
        assert record_problems(root, record) == []
        assert artifact_id == artifact["artifact_id"]
        # what nothing models yet is still stored and queryable
        assert record["bill"]["futureField"] == {"nested": "nothing models this yet"}
        assert record["bill"]["cboCostEstimates"]["item"][0]["url"].startswith("https://www.cbo.gov/")
    assert _one(
        "SELECT r.record #>> '{bill,futureField,nested}' AS v FROM core.bill_source_record r "
        "JOIN core.bill b USING (bill_id) WHERE b.bill_number = '1' AND b.legislative_session = '998'"
    ) == "nothing models this yet"

    assert (_count("bill_summary"), _count("bill_law")) == (6, 3)
    assert (_count("bill_related_bill"), _count("bill_amendment")) == (3, 3)
    cbo = _rows(
        "SELECT c.source_ordinal, c.published_at, c.title, c.source_url, c.description, c.source_member "
        "FROM core.bill_cbo_cost_estimate c JOIN core.bill b USING (bill_id) "
        "WHERE b.bill_number = '1' AND b.legislative_session = '998' ORDER BY 1"
    )
    assert len(cbo) == 1
    ordinal, published_at, title, source_url, description, source_member = cbo[0]
    assert (ordinal, title, source_url, description, source_member) == (
        1,
        "CBO estimate 1",
        "https://www.cbo.gov/publication/1",
        "CBO description 1",
        "BILLSTATUS-998hr1.xml",
    )
    assert published_at.isoformat().startswith("2024-02-01T05:00:00")
    summary = _rows(
        "SELECT s.source_ordinal, s.version_code, s.action_date, s.action_description, s.text, "
        "s.update_date, s.source_member FROM core.bill_summary s JOIN core.bill b USING (bill_id) "
        "WHERE b.bill_number = '1' AND b.legislative_session = '998' ORDER BY 1"
    )
    assert [r[1] for r in summary] == ["00", "49"]
    assert str(summary[0][2]) == "2024-01-01" and summary[0][3] == "Introduced in House"
    assert summary[0][4] == "<p>Summary of 1</p>"  # layout whitespace stripped, HTML kept
    assert summary[1][4] == "<p>Second Summary of 1</p>"  # the <cdata><text> spelling
    assert summary[0][5].isoformat().startswith("2024-01-03T05:00:00") and summary[0][6] == "BILLSTATUS-998hr1.xml"
    assert _rows(
        "SELECT l.law_type, l.law_number FROM core.bill_law l JOIN core.bill b USING (bill_id) "
        "WHERE b.bill_number = '2' AND b.legislative_session = '998'"
    ) == [("Public Law", "998-2")]
    assert _rows(
        "SELECT r.related_congress, r.related_bill_type, r.related_bill_number, r.title, r.relationships "
        "FROM core.bill_related_bill r JOIN core.bill b USING (bill_id) "
        "WHERE b.bill_number = '3' AND b.legislative_session = '998'"
    ) == [(998, "hr", "103", "Related to 3", [{"type": "Identical bill", "identified_by": "CRS"}])]
    amendment = _rows(
        "SELECT a.amendment_congress, a.amendment_type, a.amendment_number, a.chamber, a.purpose, "
        "a.sponsor_bioguide_id, a.latest_action_date, a.latest_action_text "
        "FROM core.bill_amendment a JOIN core.bill b USING (bill_id) "
        "WHERE b.bill_number = '1' AND b.legislative_session = '998'"
    )[0]
    assert amendment[:6] == (998, "HAMDT", "501", "House of Representatives", "Purpose 1", "T998001")
    assert str(amendment[6]) == "2024-01-06" and amendment[7] == "Amendment offered"
    # every promoted row carries its evidence
    for table in PROMOTED:
        assert _one(
            f"SELECT count(*) AS n FROM core.{table} t JOIN core.bill b USING (bill_id) "
            "WHERE b.legislative_session = '998' AND t.source_artifact_id IS DISTINCT FROM %s",
            artifact["artifact_id"],
        ) == 0, table


def test_a_bill_loaded_before_records_existed_gains_its_record_without_duplicates(
    origin: FakeOrigin,
) -> None:
    """The 172,709 bills loaded before Story 9.5b have children but no record row."""
    _sync(origin)
    before = _snapshot()
    with connect() as conn:  # the state the live database is in today
        for table in PROMOTED:
            conn.execute(f"DELETE FROM core.{table} WHERE bill_id IN {_BILL_IDS}")
        conn.commit()
    assert _count("bill_source_record") == 0 and _bills() == 3

    connector = _sync(origin)

    assert origin.downloads == [KEY]  # the bytes were already here and unchanged
    assert connector.result["items"][0]["already_loaded"] == 0
    assert connector.result["bills_loaded"] == 3
    assert _snapshot() == before  # same rows everywhere, none duplicated, records back
    assert _one("SELECT count(*) AS n FROM ingest.artifact WHERE artifact_key = %s", KEY) == 1

    again = _sync(origin)  # and now it is a no-op
    assert again.result["bills_loaded"] == 0 and _snapshot() == before


def test_a_refresh_replaces_the_record_and_the_promoted_rows(origin: FakeOrigin) -> None:
    _sync(origin)
    first = _artifact()
    origin.publish({**_members(range(1, 4)), **_members([1], summary="Revised")}, LATER)

    connector = _sync(origin)

    second = _artifact()
    assert second["artifact_id"] != first["artifact_id"]
    for table in PROMOTED:
        assert _one(f"SELECT count(*) AS n FROM core.{table} WHERE source_artifact_id = %s",
                    first["artifact_id"]) == 0, table
    assert (_count("bill_source_record"), _count("bill_summary")) == (3, 6)  # replaced, not added
    assert (_count("bill_law"), _count("bill_related_bill"), _count("bill_amendment")) == (3, 3, 3)
    assert _count("bill_cbo_cost_estimate") == 3
    assert _one(
        "SELECT s.text FROM core.bill_summary s JOIN core.bill b USING (bill_id) "
        "WHERE b.bill_number = '1' AND b.legislative_session = '998' AND s.version_code = '00'"
    ) == "<p>Revised of 1</p>"
    assert connector.result["superseded_rows_replaced"] > 0


def _lines() -> tuple[list[tuple], list[tuple]]:
    return _rows(
        "SELECT amendment_number, entry, action_time, action_code, text, committee_codes, vote_chamber, vote_congress, vote_session, vote_roll "
        "FROM core.amendment_action WHERE amendment_congress = 998 ORDER BY 1, 2"
    ), _rows("SELECT amendment_number, bioguide_id, is_original, sponsored_on::text FROM core.amendment_cosponsor WHERE amendment_congress = 998 ORDER BY 1")


def test_amendments_keep_their_actions_votes_and_cosponsors(origin: FakeOrigin) -> None:
    _sync(origin)
    actions, cosponsors = _lines()
    assert len(actions) == 6 and actions[0] == ("501", 1, "10:44:04", "H32111", "Agreed to", None, "house", 998, 1, 1)
    assert actions[1] == ("501", 2, None, None, None, ["hsii00"], None, None, None, None)
    assert cosponsors[0] == ("501", "T998002", True, "2024-01-06") and len(cosponsors) == 3


def test_amendments_loaded_before_their_lines_were_read_are_filled_without_a_download(origin: FakeOrigin) -> None:
    _sync(origin)
    before = _lines()
    with connect() as conn:
        conn.execute("DELETE FROM core.amendment_action WHERE amendment_congress = 998")
        conn.execute("DELETE FROM core.amendment_cosponsor WHERE amendment_congress = 998")
        conn.commit()

    again = _sync(origin, batch_size=2)

    assert again.result["bills_loaded"] == 0 and origin.downloads == [KEY]
    assert _lines() == before


def test_a_refresh_replaces_amendment_lines_and_drops_those_of_a_withdrawn_amendment(origin: FakeOrigin) -> None:
    _sync(origin)
    changed = _members(range(1, 4))
    name = "BILLSTATUS-998hr1.xml"
    head, rest = changed[name].split("<amendments>")
    changed[name] = head + rest.split("</amendments>")[1]
    origin.publish(changed, LATER)
    _sync(origin)
    actions, cosponsors = _lines()
    assert {row[0] for row in actions} == {row[0] for row in cosponsors} == {"502", "503"}
    assert (len(actions), len(cosponsors)) == (4, 2)
    current = _artifact()["artifact_id"]
    assert _one("SELECT count(*) AS n FROM core.amendment_action WHERE amendment_congress = 998 AND source_artifact_id <> %s", current) == 0


def test_cbo_migration_backfills_existing_records_idempotently(origin: FakeOrigin) -> None:
    """Existing complete members are backfilled without waiting for a future source refresh."""
    import importlib

    _sync(origin)
    with connect() as conn:
        conn.execute(f"DELETE FROM core.bill_cbo_cost_estimate WHERE bill_id IN {_BILL_IDS}")
        conn.commit()
    assert _count("bill_source_record") == 3 and _count("bill_cbo_cost_estimate") == 0

    migration = importlib.import_module("migrations.versions.e8c2a9d14b59_bill_cbo_cost_estimates")
    with engine().begin() as connection:
        migration._backfill(connection)
        migration._backfill(connection)

    assert _count("bill_cbo_cost_estimate") == 3


def test_the_record_is_never_left_without_its_bill_after_a_killed_batch(tmp_path: Path) -> None:
    origin = FakeOrigin(tmp_path, _members(range(1, 6)))
    with _die_on_save(3), pytest.raises(RuntimeError, match="killed"):
        _sync(origin, batch_size=2)

    # the first batch (2 bills) committed with its record and promoted rows; the second rolled back
    assert (_bills(), _count("bill_source_record"), _count("bill_summary")) == (2, 2, 4)
    assert _count("bill_amendment") == 2

    _sync(origin, batch_size=2)
    assert (_bills(), _count("bill_source_record"), _count("bill_summary")) == (5, 5, 10)


# -- ADR-0003 harness ---------------------------------------------------------
def _digest(rows: list[tuple]) -> str:
    return hashlib.sha256(repr(sorted(rows)).encode()).hexdigest()


def _snapshot() -> dict[str, object]:
    key = "b.bill_type || b.bill_number"
    where = "WHERE b.legislative_session = '998'"
    tables = {
        "bills": "SELECT bill_type, bill_number, title, introduced_date, latest_action_date, latest_action "
        "FROM core.bill b WHERE b.legislative_session = '998'",
        "actions": f"SELECT {key}, a.source_member, a.source_ordinal, a.action_date, a.description "
        f"FROM core.bill_action a JOIN core.bill b USING (bill_id) {where}",
        "sponsorships": f"SELECT {key}, s.member_namespace, s.member_external_id, s.role "
        f"FROM core.bill_sponsorship s JOIN core.bill b USING (bill_id) {where}",
        "committees": f"SELECT {key}, c.external_id, c.name FROM core.bill_committee c "
        f"JOIN core.bill b USING (bill_id) {where}",
        "subjects": f"SELECT {key}, s.external_id, s.label FROM core.bill_subject s "
        f"JOIN core.bill b USING (bill_id) {where}",
        "identifiers": f"SELECT {key}, i.namespace, i.external_id FROM core.bill_identifier i "
        f"JOIN core.bill b USING (bill_id) {where}",
        "records": f"SELECT {key}, r.source_member, r.record_sha256 FROM core.bill_source_record r "
        f"JOIN core.bill b USING (bill_id) {where}",
        "summaries": f"SELECT {key}, s.source_ordinal, s.version_code, s.text FROM core.bill_summary s "
        f"JOIN core.bill b USING (bill_id) {where}",
        "laws": f"SELECT {key}, l.law_type, l.law_number FROM core.bill_law l "
        f"JOIN core.bill b USING (bill_id) {where}",
        "related_bills": f"SELECT {key}, r.related_bill_number, r.relationships::text "
        f"FROM core.bill_related_bill r JOIN core.bill b USING (bill_id) {where}",
        "amendments": f"SELECT {key}, a.amendment_number, a.sponsor_bioguide_id FROM core.bill_amendment a "
        f"JOIN core.bill b USING (bill_id) {where}",
        "cbo_cost_estimates": f"SELECT {key}, c.source_ordinal, c.published_at, c.title, c.source_url, c.description "
        f"FROM core.bill_cbo_cost_estimate c JOIN core.bill b USING (bill_id) {where}",
    }
    out: dict[str, object] = {}
    for name, sql in tables.items():
        rows = _rows(sql)
        out[name] = len(rows)
        out[f"{name}_digest"] = _digest(rows)
    return out


@contextmanager
def _die_on_save(call_number: int, error: type[BaseException] = RuntimeError) -> Iterator[None]:
    """Make the Nth bill write raise, like a process killed between two bills."""
    calls = {"n": 0}
    real = billstatus.save_billstatus_bill

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == call_number:
            raise error("killed")
        return real(*args, **kwargs)

    with patch.object(billstatus, "save_billstatus_bill", flaky):
        yield


def test_billstatus_meets_the_load_contract_run_twice_wipe_reload_and_kill_resume(
    tmp_path: Path,
) -> None:
    origin = FakeOrigin(tmp_path, _members(range(1, 6)))

    def wipe() -> None:  # derived rows only; the retained zip and its registry row stay
        with connect() as conn:
            for statement in (
                f"DELETE FROM core.bill_document WHERE bill_id IN {_BILL_IDS}",
                *_PROMOTED_DELETES,
                f"DELETE FROM core.bill_action WHERE bill_id IN {_BILL_IDS}",
                f"DELETE FROM core.bill_sponsorship WHERE bill_id IN {_BILL_IDS}",
                f"DELETE FROM core.bill_committee WHERE bill_id IN {_BILL_IDS}",
                f"DELETE FROM core.bill_subject WHERE bill_id IN {_BILL_IDS}",
                f"DELETE FROM core.bill_identifier WHERE bill_id IN {_BILL_IDS}",
                "DELETE FROM core.bill WHERE jurisdiction = 'us' AND legislative_session = '998'",
            ):
                conn.execute(statement)
            conn.commit()

    case = IdempotencyCase(
        name="billstatus",
        load=lambda: _sync(origin, batch_size=2),
        snapshot=_snapshot,
        wipe=wipe,
        interrupt=_die_on_save,
        points=(1, 3, 5),  # first write, mid second batch, the last bill
        atomic=False,  # committed batches stay; the resume must finish the rest
    )
    check_all(case)
    assert _bills() == 5
    assert _one("SELECT count(*) AS n FROM ingest.artifact WHERE artifact_key = %s", KEY) == 1
