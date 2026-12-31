"""Nominations and treaties from Congress.gov: every line kept, reruns fetch only what changed, and gaps are reported."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.data_checks import load_checks
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.executive_business import (
    ExecutiveBusinessConnector,
    Fields,
    read_amendment,
    read_nomination,
    read_treaty,
    save,
)
from opendiscourse_research.providers.congress_bills import CongressBillClient

V3 = "https://api.congress.gov/v3"


class _Congress:
    """Answers like api.congress.gov from a table of addresses, two items to a page."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.broken: set[str] = set()
        self.published = 2
        self.repeated: list[dict[str, Any]] = []  # further entries of the list
        self.updated = {"79-5": "2026-01-01T00:00:00Z", "882": "2026-01-01T00:00:00Z"}
        people = [{"ordinal": n, "firstName": f"First{n}", "lastName": f"Last{n}"} for n in (1, 2, 3)]
        self.replies: dict[str, dict[str, Any]] = {
            "/nomination/117/79-5": {"nomination": self.nomination("79-5", 79, "05", [self.position("79-5", 1)], hearings={"count": 1})},
            "/nomination/117/79-5/1": {"nominees": people[:1]},
            "/nomination/117/79-5/actions": {"actions": [
                {"actionCode": "S05310", "actionDate": "2021-02-08", "type": "Floor", "text": "Confirmed.", "committees": [{"name": "Armed Services", "systemCode": "ssas00"}]},
                {"actionCode": "S05120", "actionDate": "2021-01-20", "type": "IntroReferral", "text": "Received."}]},
            "/nomination/117/79-5/committees": {"committees": [
                {"systemCode": "ssas00", "name": "Armed Services", "chamber": "Senate", "type": "Standing", "url": "x",
                 "activities": [{"name": "Referred To", "date": "2021-01-20T21:00:00Z"}, {"name": "Discharged From", "date": "2021-02-02T21:00:00Z"}]}]},
            "/nomination/117/79-5/hearings": {"hearings": [{"chamber": "Senate", "citation": "S.Hrg.117-1", "number": 1, "date": "2021-02-02", "jacketNumber": 45585}]},
            "/nomination/117/882": {"nomination": self.nomination("882", 882, "00", [self.position("882", 3)], isList=True)},
            "/nomination/117/882/1": {"nominees": people},
            "/nomination/117/882/actions": {"actions": []},
        }

    @staticmethod
    def position(name: str, count: int) -> dict[str, Any]:
        return {"ordinal": 1, "positionTitle": "Deputy", "organization": "Defense", "nomineeCount": count, "url": f"{V3}/nomination/117/{name}/1?format=json"}

    @staticmethod
    def nomination(name: str, number: int, part: str, nominees: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
        return {"congress": 117, "number": number, "partNumber": part, "citation": f"PN{name}", "receivedDate": "2021-01-20", "nominationType": {"isCivilian": True},
                "latestAction": {"actionDate": "2021-02-08", "text": "Confirmed."}, "actions": {"count": 2}, "committees": {"count": 1 if name == "79-5" else 0}, "nominees": nominees, **more}

    def answer(self, request: httpx.Request) -> httpx.Response:
        path, offset = request.url.path.removeprefix("/v3"), int(request.url.params.get("offset", 0))
        self.calls.append(path)
        if path in self.broken:
            return httpx.Response(404)
        if path == "/nomination/117":
            items = [{**self.replies[f"/nomination/117/{name}"]["nomination"], "updateDate": updated, "url": f"{V3}{path}/{name}?format=json"} for name, updated in self.updated.items()] + self.repeated
            return httpx.Response(200, json={"nominations": items, "pagination": {"count": self.published}})
        body = dict(self.replies[path])
        for name, lines in list(body.items()):
            if isinstance(lines, list) and len(lines) > offset + 2:
                body["pagination"] = {"next": f"{V3}{path}?offset={offset + 2}&limit=250&format=json"}
            if isinstance(lines, list):
                body[name] = lines[offset : offset + 2]
        return httpx.Response(200, json=body)

    def load(self) -> dict[str, Any]:
        self.calls.clear()
        client = CongressBillClient(http=httpx.Client(transport=httpx.MockTransport(self.answer)), api_key="test")
        connector = ExecutiveBusinessConnector("nomination", 117, client=client)
        run_connector(connector)
        return connector.result


def _query(statement: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(statement).fetchall()]


@pytest.fixture
def congress(tmp_path: Path) -> Iterator[_Congress]:
    """An empty copy of the schema: these tests never see a real database."""
    with cloned_database():
        old, settings.data_root = settings.data_root, str(tmp_path)
        try:
            sync_inventory()
            yield _Congress()
        finally:
            settings.data_root = old


@pytest.mark.db
def test_every_line_of_a_nomination_is_stored_and_later_pages_are_read(congress: _Congress) -> None:
    result = congress.load()
    assert (result["saved"], result["complete"], result["unknown_fields"]) == (2, True, [])
    assert _query("SELECT number, part, citation, is_civilian, is_list FROM core.nomination ORDER BY 1") == [(79, 5, "PN79-5", True, False), (882, 0, "PN882", True, True)]
    assert _query("SELECT number, count(*) FROM core.nominee GROUP BY 1 ORDER BY 1") == [(79, 1), (882, 3)]
    assert _query("SELECT activity FROM core.nomination_committee ORDER BY entry") == [("Referred To",), ("Discharged From",)]
    assert _query("SELECT committee_codes FROM core.nomination_action ORDER BY entry") == [(["ssas00"],), (None,)]
    assert _query("SELECT citation FROM core.nomination_hearing") == [("S.Hrg.117-1",)]
    [(path,)] = _query("SELECT local_path FROM ingest.artifact WHERE artifact_key = 'nomination/117/882'")
    assert len(json.loads(Path(path).read_bytes())["/nomination/117/882/1"]) == 2, "both pages are kept as sent"


@pytest.mark.db
def test_a_rerun_fetches_only_what_changed_and_replaces_it(congress: _Congress) -> None:
    congress.load()
    assert congress.load()["saved"] == 0
    assert congress.calls == ["/nomination/117"]
    congress.updated["882"] = "2026-02-01T00:00:00Z"
    congress.replies["/nomination/117/882/1"]["nominees"].pop()
    assert congress.load()["saved"] == 1
    assert _query("SELECT count(*) FROM core.nominee WHERE number = 882") == [(2,)]


@pytest.mark.db
def test_a_lost_row_is_loaded_again_and_noticed_by_the_check(congress: _Congress) -> None:
    [check] = [item for item in load_checks() if item.id == "executive-business-complete"]

    def problems() -> list[Any]:
        return [detail for item, detail in _query(check.sql) if item == "nominations of Congress 117"]

    assert _query(check.sql) == [], "nothing is asked of a database without these records"
    congress.load()
    assert problems() == []
    with connect() as conn:
        conn.execute("DELETE FROM core.nomination WHERE number = 882")
        conn.commit()
    assert problems() == ["Congress.gov listed 2, held 1"]
    assert congress.load()["saved"] == 1
    assert problems() == []


@pytest.mark.db
def test_a_treaty_the_publisher_counts_twice_is_not_missing_but_a_lost_one_is(congress: _Congress) -> None:
    """Congress.gov counted 29 treaties of the 108th Congress, one of them twice: a run that succeeded saw 28 different ones."""
    [check] = [item for item in load_checks() if item.id == "executive-business-complete"]
    congress.load()
    with connect() as conn:
        conn.execute("UPDATE ingest.run_target SET target = 'core.treaty', rows_parsed = 3, rows_inserted = 1, rows_skipped = 1 WHERE target = 'core.nomination'")
        conn.execute("INSERT INTO core.treaty (congress_received, number, suffix, countries, index_terms, related_documents, source_artifact_id) SELECT 117, n, '', '{}', '{}', '{}', source_artifact_id FROM core.nomination, generate_series(1, 2) n WHERE number = 882")
        conn.commit()

    def problems() -> list[Any]:
        return [detail for item, detail in _query(check.sql) if item == "treaties of Congress 117"]

    assert problems() == []
    with connect() as conn:
        conn.execute("DELETE FROM core.treaty WHERE number = 2")
        conn.commit()
    assert problems() == ["Congress.gov listed 2, held 1"]


@pytest.mark.db
def test_a_refused_record_stops_the_run_and_the_next_one_goes_on(congress: _Congress) -> None:
    congress.broken = {"/nomination/117/882/1"}
    with pytest.raises(RuntimeError, match="refused"):
        congress.load()
    assert _query("SELECT count(*) FROM core.nomination WHERE number = 882") == [(0,)]
    congress.broken = set()
    congress.load()
    assert _query("SELECT count(*) FROM core.nomination") == [(2,)]


@pytest.mark.db
def test_a_short_list_is_read_again_and_reported(congress: _Congress) -> None:
    congress.published = 3
    result = congress.load()
    assert (result["listed"], result["published"], result["complete"]) == (2, 3, False)
    assert congress.calls.count("/nomination/117") == 3
    assert _query("SELECT status FROM ingest.run WHERE dataset_id = 'congress.nominations' ORDER BY started_at DESC LIMIT 1") == [("partial",)]


@pytest.mark.db
def test_a_record_listed_twice_is_not_a_missing_one(congress: _Congress) -> None:
    """Congress.gov lists treaty 110-5 twice, once empty, and counts both; two pages that repeat one entry hide another."""
    congress.published = 3
    congress.repeated = [{"congress": 117, "number": 882, "updateDate": "2025-01-01T00:00:00Z", "url": f"{V3}/nomination/117/882?format=json"}]
    result = congress.load()
    assert (result["listed"], result["published"], result["saved"], result["complete"]) == (2, 3, 2, True)
    congress.repeated[0]["updateDate"] = congress.updated["882"]
    assert congress.load()["complete"] is False


def test_a_new_field_is_reported() -> None:
    fields = Fields()
    item = {**_Congress.nomination("1", 1, "00", []), "somethingNew": 1}
    rows = read_nomination({"/n": {"nomination": item}}, "/n", fields)
    assert fields.unknown == {"nomination.somethingNew"}
    assert rows["nominee"] == []


def test_a_treaty_reads_its_countries_titles_and_committees() -> None:
    fields = Fields()
    item = {"congressReceived": 105, "number": 1, "suffix": "A", "topic": "Arms Control", "transmittedDate": "1997-01-07T00:00:00Z", "resolutionText": "", "oldNumber": "A, 90-1   ",
            "countriesParties": [{"name": "Mexico"}], "indexTerms": [{"name": "MINES"}], "relatedDocs": [{"citation": "Ex. Rept. 105-22", "url": "x"}],
            "titles": [{"title": "Mines Protocol", "titleType": "Treaty - Short Title"}]}
    replies = {"/t": {"treaty": [item]}, "/t/committees": {"treatyCommittees": [{"name": "Foreign Relations", "systemCode": "ssfr00", "chamber": "Senate", "type": "Standing"}]},
               "/t/actions": {"actions": [{"actionDate": "1997-01-07", "text": "Received.", "committee": {"systemCode": "ssfr00", "name": "Foreign Relations"}}]}}
    rows = read_treaty(replies, "/t", fields)
    treaty = rows["treaty"][0]
    assert (treaty["countries"], treaty["related_documents"], treaty["resolution_text"], treaty["old_number"], treaty["transmitted_date"]) == (["Mexico"], ["Ex. Rept. 105-22"], None, "A, 90-1", "1997-01-07")
    assert rows["treaty_action"][0]["committee_codes"] == ["ssfr00"]
    assert rows["treaty_committee"][0]["activity"] is None
    assert fields.unknown == set()


def _amendment(**more: Any) -> dict[str, Any]:
    base = "/amendment/107/samdt/17"
    item = {"congress": 107, "type": "SAMDT", "number": "17", "chamber": "Senate", "purpose": "To test.", "submittedDate": "2001-03-01T05:00:00Z", "updateDate": "2026-01-01T00:00:00Z",
            "latestAction": {"actionDate": "2001-03-02", "text": "Agreed to.", "links": []}, "sponsors": [{"bioguideId": "A000001", "fullName": "Sen. A"}, {"name": "Agriculture Committee"}],
            "amendedBill": {"congress": 107, "type": "HR", "number": "10"}, "amendedAmendment": {"congress": 107, "type": "SAMDT", "number": "9"}, "actions": {"count": 2}, **more}
    return {base: {"amendment": item},
            f"{base}/actions": {"actions": [
                {"actionDate": "2001-03-02", "text": "Agreed to by Yea-Nay Vote.", "type": "Floor", "recordedVotes": [{"chamber": "Senate", "congress": 107, "sessionNumber": 1, "rollNumber": 20, "date": "2001-03-02T15:00:00Z", "url": "x"}]},
                {"actionDate": "2001-03-01", "text": "Proposed.", "type": "Floor"}]},
            f"{base}/cosponsors": {"cosponsors": [{"bioguideId": "B000002", "fullName": "Sen. B", "party": "D", "state": "NY", "sponsorshipDate": "2001-03-01", "isOriginalCosponsor": True}]},
            f"{base}/text": {"textVersions": [{"type": "Submitted", "date": "2001-03-01T05:00:00Z", "formats": [{"type": "HTML", "url": "u1"}, {"type": "PDF", "url": "u2"}]}]}}


def test_an_amendment_keeps_the_notes_of_congress_gov_as_printed() -> None:
    fields, notes = Fields(), [{"text": "The Record prints another number."}]
    rows = read_amendment(_amendment(notes=notes), "/amendment/107/samdt/17", fields)
    assert rows["bill_amendment"][0]["metadata"]["notes"] == notes
    assert fields.unknown == set()


def test_an_amendment_keeps_its_votes_sponsors_and_every_text() -> None:
    fields = Fields()
    rows = read_amendment(_amendment(), "/amendment/107/samdt/17", fields)
    line = rows["bill_amendment"][0]
    assert rows["bill"] == [{"congress": "107", "type": "hr", "number": "10"}]
    assert (line["sponsor_bioguide_id"], line["metadata"]) == ("A000001", {"amended_amendment": {"congress": "107", "type": "SAMDT", "number": "9"}, "sponsors_without_id": ["Agriculture Committee"]})
    assert [(a["vote_chamber"], a["vote_roll"]) for a in rows["amendment_action"]] == [("senate", 20), (None, None)]
    assert [t["url"] for t in rows["amendment_text"]] == ["u1", "u2"]
    assert fields.unknown == set()


@pytest.mark.db
def test_an_amendment_waits_for_its_bill_and_is_replaced_not_repeated(congress: _Congress) -> None:
    key = {"amendment_congress": 107, "amendment_type": "SAMDT", "amendment_number": "17"}
    replies, base = _amendment(), "/amendment/107/samdt/17"
    congress.load()
    [(artifact,)] = _query("SELECT artifact_id FROM ingest.artifact LIMIT 1")
    with connect() as conn:
        assert not save(conn, "amendment", key, read_amendment(replies, base, Fields()), str(artifact))
        conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, title) VALUES ('us', '107', 'hr', '10', 'A bill')")
        for _ in range(2):
            assert save(conn, "amendment", key, read_amendment(replies, base, Fields()), str(artifact))
        conn.commit()
    assert _query("SELECT b.bill_number, a.purpose FROM core.bill_amendment a JOIN core.bill b USING (bill_id)") == [("10", "To test.")]
    assert [_query(f"SELECT count(*) FROM core.amendment_{part}") for part in ("action", "cosponsor", "text")] == [[(2,)], [(1,)], [(2,)]]


@pytest.mark.db
def test_an_amendment_that_names_no_bill_is_kept_and_marked(congress: _Congress) -> None:
    """Congress.gov lists S.Amdt. 4204 of the 107th Congress with a date and nothing else."""
    replies, base = _amendment(amendedBill=None), "/amendment/107/samdt/17"
    key = {"amendment_congress": 107, "amendment_type": "SAMDT", "amendment_number": "17"}
    congress.load()
    [(artifact,)] = _query("SELECT artifact_id FROM ingest.artifact LIMIT 1")
    with connect() as conn:
        assert save(conn, "amendment", key, read_amendment(replies, base, Fields()), str(artifact))
        conn.commit()
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("UPDATE core.bill_amendment SET metadata = '{}'")
        conn.rollback()
    assert _query("SELECT bill_id, treaty_number, metadata ->> 'names_no_bill' FROM core.bill_amendment") == [(None, None, "true")]


@pytest.mark.db
def test_an_amendment_to_a_treaty_names_the_treaty(congress: _Congress) -> None:
    replies, base = _amendment(amendedBill=None, amendedTreaty={"congress": 100, "treatyNumber": 11, "url": "x"}), "/amendment/107/samdt/17"
    congress.load()
    [(artifact,)] = _query("SELECT artifact_id FROM ingest.artifact LIMIT 1")
    fields = Fields()
    with connect() as conn:
        assert save(conn, "amendment", {"amendment_congress": 107, "amendment_type": "SAMDT", "amendment_number": "17"}, read_amendment(replies, base, fields), str(artifact))
        conn.commit()
    assert _query("SELECT bill_id, treaty_congress, treaty_number FROM core.bill_amendment") == [(None, 100, 11)]
    assert fields.unknown == set()


class _Texts:
    """Congress.gov's amendments of the 113th Congress: one with two formats of a text, one without any text."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.updated = {"1": "2026-01-01T00:00:00Z", "2": "2026-01-01T00:00:00Z"}
        self.published = 2
        self.versions: dict[str, list[dict[str, Any]]] = {"1": [{"type": "Submitted", "date": "2013-03-01T05:00:00Z", "formats": [{"type": "HTML", "url": "u1"}, {"type": "PDF", "url": "u2"}]}], "2": []}

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/v3")
        self.calls.append(path)
        if path == "/amendment/113":
            items = [{"congress": 113, "type": "SAMDT", "number": n, "updateDate": day, "url": f"{V3}{path}/samdt/{n}?format=json"} for n, day in self.updated.items()]
            return httpx.Response(200, json={"amendments": items, "pagination": {"count": self.published}})
        return httpx.Response(200, json={"textVersions": self.versions[path.split("/")[4]], "pagination": {"count": 1}})

    def load(self) -> dict[str, Any]:
        self.calls.clear()
        connector = ExecutiveBusinessConnector("amendment-text", 113, client=CongressBillClient(http=httpx.Client(transport=httpx.MockTransport(self.answer)), api_key="test"))
        run_connector(connector)
        return connector.result


@pytest.mark.db
def test_later_amendments_get_only_their_texts_and_an_empty_answer_is_remembered(congress: _Congress) -> None:
    texts = _Texts()
    result = texts.load()
    assert (result["kind"], result["saved"], result["complete"], result["unknown_fields"]) == ("amendment-text", 2, True, [])
    assert set(texts.calls) == {"/amendment/113", "/amendment/113/samdt/1/text", "/amendment/113/samdt/2/text"}
    assert _query("SELECT amendment_number, entry, format, url FROM core.amendment_text ORDER BY 1, 2") == [("1", 1, "HTML", "u1"), ("1", 2, "PDF", "u2")]
    assert _query("SELECT count(*) FROM core.bill_amendment") == [(0,)], "the amendment itself comes from GovInfo's bill files"
    assert texts.load()["saved"] == 0
    assert texts.calls == ["/amendment/113"], "neither the known text nor the known absence is asked for again"
    texts.updated["2"], texts.versions["2"] = "2026-02-01T00:00:00Z", [{"type": "Proposed", "date": None, "formats": [{"type": "PDF", "url": "u3"}]}]
    assert texts.load()["saved"] == 1
    assert _query("SELECT url FROM core.amendment_text WHERE amendment_number = '2'") == [("u3",)]


@pytest.mark.db
def test_an_amendment_congress_lists_but_no_bill_file_holds_is_named_until_it_is_held(congress: _Congress) -> None:
    _Texts().load()  # two amendments of the 113th, the second without any text
    [check] = [c for c in load_checks() if c.id == "amendments-listed-are-held"]
    assert [(item, detail.split(" (")[0]) for item, detail in _query(check.sql)] == [("113 samdt", "2 amendments missing, the first 1")]
    [(artifact,)] = _query("SELECT artifact_id FROM ingest.artifact LIMIT 1")
    with connect() as conn:
        for left, number in (("1 amendments missing, the first 2", "1"), (None, "2")):
            conn.execute("INSERT INTO core.bill_amendment (amendment_congress, amendment_type, amendment_number, source_artifact_id, source_member, source_ordinal, treaty_congress, treaty_number) VALUES (113, 'SAMDT', %s, %s, 'x', %s, 112, 6)",
                         (number, artifact, int(number)))
            conn.commit()
            assert [detail.split(" (")[0] for _, detail in _query(check.sql)] == ([left] if left else [])


@pytest.mark.db
def test_lost_texts_are_loaded_again_and_a_congress_never_asked_is_noticed(congress: _Congress) -> None:
    texts = _Texts()
    texts.load()
    [check] = [c for c in load_checks() if c.id == "amendment-texts-asked"]
    missing = [row[0] for row in _query(check.sql)]
    assert "Congress 113" not in missing and "Congress 108" in missing
    texts.published = 3
    assert texts.load()["complete"] is False
    assert ("Congress 113", "Congress.gov listed 3 amendments, asked for the texts of 2") in _query(check.sql)
    with connect() as conn:
        conn.execute("DELETE FROM core.amendment_text")
        conn.commit()
    texts.published = 2
    assert texts.load()["saved"] == 1, "only the amendment that had a text"
    assert _query("SELECT count(*) FROM core.amendment_text") == [(2,)]


class _Later:
    """Four amendments of the 113th Congress: one to a treaty, one that names nothing, one to a bill, and one that the bill file already brought."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.updated = dict.fromkeys(("1", "2", "3", "4"), "2026-01-01T00:00:00Z")
        self.purpose = "To test."
        self.changes = {"1": {"amendedTreaty": {"congress": 111, "treatyNumber": 5, "url": "x"}}, "2": {}, "3": {"amendedBill": {"congress": 113, "type": "S", "number": "9"}}}

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/v3")
        self.calls.append(path)
        if path == "/amendment/113":
            items = [{"congress": 113, "type": "SAMDT", "number": n, "updateDate": day, "url": f"{V3}{path}/samdt/{n}?format=json"} for n, day in self.updated.items()]
            return httpx.Response(200, json={"amendments": items, "pagination": {"count": 4}})
        if path.endswith("/actions"):
            return httpx.Response(200, json={"actions": [{"actionDate": "2013-03-01", "type": "Floor", "text": "Proposed."}]})
        item = {"congress": 113, "type": "SAMDT", "number": path[-1], "chamber": "Senate", "purpose": self.purpose, "actions": {"count": 1}, "textVersions": {"count": 1}, **self.changes[path[-1]]}
        return httpx.Response(200, json={"amendment": item})

    def load(self) -> dict[str, Any]:
        self.calls.clear()
        connector = ExecutiveBusinessConnector("amendment", 113, client=CongressBillClient(http=httpx.Client(transport=httpx.MockTransport(self.answer)), api_key="test"))
        run_connector(connector)
        return connector.result


@pytest.mark.db
def test_only_later_amendments_that_the_bill_files_leave_out_are_read(congress: _Congress) -> None:
    congress.load()
    [(artifact,)] = _query("SELECT artifact_id FROM ingest.artifact LIMIT 1")
    with connect() as conn:
        bill = conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, title) VALUES ('us', '113', 's', '9', 'A bill') RETURNING bill_id").fetchone()["bill_id"]
        conn.execute("INSERT INTO core.bill_amendment (amendment_congress, amendment_type, amendment_number, bill_id, purpose, source_artifact_id, source_member, source_ordinal) "
                     "VALUES (113, 'SAMDT', '4', %s, 'From the bill file', %s, 'x', 1)", (bill, artifact))
        conn.execute("INSERT INTO core.amendment_text (amendment_congress, amendment_type, amendment_number, entry, url, source_artifact_id) VALUES (113, 'SAMDT', '1', 1, 'kept', %s)", (artifact,))
        conn.commit()
    later = _Later()
    result = later.load()
    assert (result["saved"], result["left_to_bill_files"], result["failed"], result["complete"], result["unknown_fields"]) == (2, ["/amendment/113/samdt/3"], [], True, [])
    assert not [call for call in later.calls if call.endswith("/text") or "/samdt/4" in call]
    stored = "SELECT amendment_number, treaty_congress, treaty_number, purpose FROM core.bill_amendment ORDER BY 1"
    assert _query(stored) == [("1", 111, 5, "To test."), ("2", None, None, "To test."), ("4", None, None, "From the bill file")]
    assert _query("SELECT count(*) FROM core.amendment_action") == [(2,)]
    assert _query("SELECT url FROM core.amendment_text") == [("kept",)], "the texts belong to amendment-text"

    assert later.load()["saved"] == 0
    assert set(later.calls) == {"/amendment/113", "/amendment/113/samdt/3", "/amendment/113/samdt/3/actions"}, "only the one that waits for its bill file is read again"
    later.updated["1"], later.updated["4"], later.purpose = "2026-02-01T00:00:00Z", "2026-02-01T00:00:00Z", "Changed."
    assert later.load()["saved"] == 1, "a changed amendment to a bill is left to the bill file"
    assert [row[3] for row in _query(stored)] == ["Changed.", "To test.", "From the bill file"]


@pytest.mark.parametrize(("kind", "number"), [("nomination", 96), ("treaty", 80), ("amendment", 96), ("amendment-text", 107), ("bill", 119)])
def test_a_congress_without_records_is_refused(kind: str, number: int) -> None:
    with pytest.raises(ValueError, match="97th"):
        ExecutiveBusinessConnector(kind, number)
