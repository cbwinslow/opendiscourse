"""BLS surveys: every line is stored once as printed, a survey is replaced whole, and anything unexpected stops that survey alone."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from db_cluster import cloned_database

pytest.importorskip("duckdb", reason="needs the ingest extra")

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import bls_series as bs
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.web import queries, series

ENDS = "\tfootnote_codes\tbegin_year\tbegin_period\tend_year\tend_period"
VALUES = "series_id        \tyear\tperiod\t       value\tfootnote_codes"


def lines(*rows: str, end: str = "\r\n") -> bytes:
    return "".join(row + end for row in rows).encode("latin-1")


def published() -> dict[str, dict[str, bytes]]:
    return {
        "cu": {
            "cu.series": lines("series_id        \tarea_code\titem_code\tseasonal\tseries_title" + ENDS,
                               "CUSR0000SA0      \t0000\tSA0\tS\tAll items, \"all\" urban\t\t1947\tM01\t2026\tM11", "CUUR0000SAF      \t0000\tSAF\tU\tCaf\xe9 food\t\t2020\tM01\t2026\tM11"),
            "cu.data.0.Current": lines(VALUES, "CUUR0000SAF      \t2026\tM11\t      101.50\tP", "CUSR0000SA0      \t2026\tM10\t           -\t9", "CUZZ0000SAX      \t2026\tM10\t           .5\t"),
            "cu.data.1.AllItems": lines(VALUES, "CUSR0000SA0      \t1947\tM01\t       21.48\t", "CUSR0000SA0      \t2026\tM10\t           -\t9", "CUUR0000SAF      \t2020\tM13\t       -0.0\t"),
            "cu.aspect": lines("series_id\tyear\tperiod\taspect_type\tvalue\tfootnote_codes", "CUSR0000SA0    \t2026\tM10\tV1\t         0.2\t", "CUSR0000SA0    \t2026\tM10\tH1\t S-Jan. 2012\t"),
            "cu.area": lines("area_code\tarea_name\tdisplay_level\tselectable\tsort_sequence", "0000\tU.S. city average\t0\tT\t1"),
            "cu.item": lines("item_code\titem_name", "SA0\tAll items\t0 \tT", "SAF\tFood"),
            "cu.period": lines("period\tmm\tmonth", "M01\tJAN  \tJanuary   ", "M10\tOCT\tOctober", end="\n"),
            "cu.txt": b"A guide\twith a tab\r\n",
        },
        "bg": {
            "bg.series": lines("series_id\tmeasure_code\tcontract_duration\tseasonal\tbegin_year\tbegin_period\tend_year\tend_period", "BGU01111001  \t01\t \tU\t1984\tQ02\t1995\tQ02"),
            "bg.data.1.AllData": lines("series_id\tyear\tperiod\tvalue\tcont_break\tstatus\tfootnote_exists", "BGU01111001  \t1984\tQ02\t       3.9\tN\tF\tN", "BGU01111001  \t1984\tQ03\t\tN\tF\tN"),
        },
        "hs": {  # its header lacks the footnote column and the empty one at the end
            "hs.series": lines("series_id\tdivision_code\tindustry_code\tdata_type_code\tcase_type_code\tbegin_year\tbegin_period\tend_year\tend_period",
                               "HSU00000001      \t00\t0000\t0\t1\t          \t1976\tA01\t1988\tA01\t"),
            "hs.data.1.AllData": lines(VALUES, "HSU00000001      \t1976\tA01\t      $15.09\t"),
        },
        "cc": {
            "cc.series": (f"series_id\tsector_code{ENDS}CCU010000100000D \t0\t \t1994\tQ05\t2003\tQ04\r\nCCU010000100000P \t1\t \t1994\tQ05\t2003\tQ04\r\n").encode(),
            "cc.data.0.Current": lines(VALUES, "CCU010000100000D \t2003\tQ04\t 1.0\t"),
        },
    }


class Bls:
    """Answers like download.bls.gov: folder pages and files."""

    def __init__(self) -> None:
        self.folders = published()
        self.changed: dict[str, str] = {}
        self.asked: list[str] = []
        self.refuse = ""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        parts = request.url.path.removeprefix("/pub/time.series/").split("/")
        self.asked.append(parts[-1] or parts[0])
        if self.refuse == parts[0]:
            return httpx.Response(403)
        files = self.folders[parts[0]]
        if parts[-1]:
            return httpx.Response(200, content=files[parts[1]])
        page = "".join(f' {self.changed.get(n, "12/10/2026")}  8:30 AM {len(b):>12} <A HREF="/pub/time.series/{parts[0]}/{n}">{n}</A><br>' for n, b in files.items())
        return httpx.Response(200, text=page + ' 1/1/2020  8:30 AM  &lt;dir&gt; <A HREF="/x/">maps</A><br>')


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.fixture
def bls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Bls:
    monkeypatch.setattr(bs, "data_root", lambda: tmp_path)
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setattr(settings, "bls_contact", "someone@example.org")
    monkeypatch.setattr(bs, "free_space_floor", lambda: 0)
    return Bls()


def _load(bls: Bls, *only: str, again: bool = False) -> dict[str, Any]:
    connector = bs.BlsSeriesConnector(only=only, again=again, transport=httpx.MockTransport(bls), sleep=lambda _: None)
    run_connector(connector)
    return connector.result


def _rows(query: str) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(query)]


def test_every_saved_survey_has_its_own_number() -> None:
    numbers = [s["number"] for s in bs.surveys().values()]
    assert len(set(numbers)) == len(numbers) == 66 and bs.surveys()["is"]["number"], "letters such as is and or must stay text in YAML"


@pytest.mark.parametrize(("name", "use"), [
    ("cu.series", "series"), ("cu.data.0.Current", "value"), ("cu.data", "value"), ("cu.aspect", "aspect"), ("cu.area", "code"),
    ("hs.case.type", "code"), ("hs.data.type", "code"), ("cu.txt", "kept"), ("cu.contacts", "kept"), ("README", "kept"), ("ec.old.series.081297", "kept")])
def test_files_are_told_apart_by_name(name: str, use: str) -> None:
    assert bs.use_of(name.split(".")[0] if "." in name else "cu", name) == use


@pytest.mark.db
def test_a_survey_is_stored_once_as_printed_and_left_alone(database: None, bls: Bls) -> None:
    found = _load(bls, "cu")
    assert found["finished"], found
    assert {k: found["loaded"]["cu"][k] for k in ("series", "values", "aspects", "undescribed", "first_year", "last_year")} == {
        "series": 3, "values": 5, "aspects": 2, "undescribed": 1, "first_year": 1947, "last_year": 2026}
    series = _rows("SELECT * FROM fact.bls_series ORDER BY series_no")
    number = bs.surveys()["cu"]["number"] * bs.SPAN
    assert [(r["series_no"], r["series_id"], r["title"], r["codes"]) for r in series] == [
        (number, "CUSR0000SA0", 'All items, "all" urban', ["0000", "SA0", "S"]), (number + 1, "CUUR0000SAF", "Caf\xe9 food", ["0000", "SAF", "U"]), (number + 2, "CUZZ0000SAX", None, None)]
    assert [(r["year"], r["period_name"], r["value"], r["notes"]) for r in _rows("SELECT * FROM fact.bls_history('CUSR0000SA0')")] == [
        (1947, "January", Decimal("21.48"), None), (2026, "October", None, "9")], "a dash is a missing value, and the repeated line is one row"
    assert [str(r["value"]) for r in _rows("SELECT value FROM fact.bls_value WHERE value IS NOT NULL ORDER BY series_no, year")] == ["21.48", "0.0", "101.50", "0.5"]
    assert [(r["aspect_type"], r["value"], r["value_text"]) for r in _rows("SELECT * FROM fact.bls_aspect ORDER BY aspect_type")] == [("H1", None, "S-Jan. 2012"), ("V1", Decimal("0.2"), None)]
    assert _rows("SELECT code, title, details FROM fact.bls_code WHERE name = 'area'") == [{"code": "0000", "title": "U.S. city average", "details": {"display_level": "0", "selectable": "T", "sort_sequence": "1"}}]
    assert _rows("SELECT details FROM fact.bls_code WHERE survey = 'cu' AND code = 'SA0'") == [{"details": {"column_3": "0", "column_4": "T"}}], "entries without a name are kept"
    assert [r["series_id"] for r in _rows("SELECT series_id FROM fact.bls_match('cu', 'item=SAF', 'seasonal=U')")] == ["CUUR0000SAF"]
    assert {r["file_name"]: (r["use"], r["line_count"]) for r in _rows("SELECT * FROM fact.bls_file")}["cu.txt"] == ("kept", None)

    asked = len(bls.asked)
    assert _load(bls, "cu")["unchanged"] == ["cu"] and len(bls.asked) == asked + 1, "only the folder page is read when nothing changed"

    bls.folders["cu"]["cu.data.1.AllItems"] = lines(VALUES, "CUSR0000SA0      \t1947\tM01\t       21.49\t")
    bls.changed["cu.data.1.AllItems"] = "1/12/2027"
    assert _load(bls, "cu")["loaded"]["cu"]["values"] == 4 and bls.asked[-2:] == ["cu.data.1.AllItems", "cu"]
    assert _rows("SELECT value FROM fact.bls_history('CUSR0000SA0') WHERE year = 1947") == [{"value": Decimal("21.49")}]


@pytest.mark.db
def test_old_surveys_with_other_forms_are_read_too(database: None, bls: Bls) -> None:
    assert _load(bls, "bg", "cc", "hs")["finished"]
    assert _rows("SELECT s.codes, s.begin_year, s.end_period, v.value FROM fact.bls_series s JOIN fact.bls_value v USING (series_no) WHERE series_id = 'HSU00000001'") == [
        {"codes": ["00", "0000", "0", "1"], "begin_year": 1976, "end_period": "A01", "value": Decimal("15.09")}]
    assert [(r["value"], r["notes"]) for r in _rows("SELECT * FROM fact.bls_history('BGU01111001')")] == [(Decimal("3.9"), "cont_break=N status=F footnote_exists=N"), (None, "cont_break=N status=F footnote_exists=N")]
    assert _rows("SELECT codes FROM fact.bls_series WHERE series_id = 'BGU01111001'") == [{"codes": ["01", None, "U"]}]
    assert [r["series_id"] for r in _rows("SELECT series_id FROM fact.bls_match('cc', 'sector=0')")] == ["CCU010000100000D"], "the header that runs into the first line hides no series"


@pytest.mark.db
@pytest.mark.parametrize(("name", "content", "reason"), [
    ("cu.data.1.AllItems", lines(VALUES, "CUSR0000SA0\t2026\tM10\t5.0\t9"), "disagree about 1 entries of bls_value"),
    ("cu.data.1.AllItems", lines(VALUES, "CUSR0000SA0\t2026\tM10\tabc\t"), "not a number: abc"),
    ("cu.data.1.AllItems", lines(VALUES, "CUSR0000SA0\t2026\tM10"), "cu.data.1.AllItems: "),
    ("cu.data.1.AllItems", lines("series_id\tyear\tperiod\tamount", "CUSR0000SA0\t2026\tM10\t1"), "unexpected columns"),
])
def test_a_surprise_stops_its_survey_and_no_other(database: None, bls: Bls, name: str, content: bytes, reason: str) -> None:
    assert _load(bls, "cu", again=True)["finished"]
    before = _rows("SELECT * FROM fact.bls_value ORDER BY 1, 2, 3")
    bls.folders["cu"][name], bls.changed[name] = content, "1/13/2027"
    found = _load(bls, "cu", "bg", again=True)
    assert reason in found["problems"]["cu"] and "bg" in found["loaded"] and not found["finished"]
    assert _rows("SELECT * FROM fact.bls_value ORDER BY 1, 2, 3") == before


@pytest.mark.db
def test_two_figures_known_to_be_printed_are_both_kept_and_neither_chosen(database: None, bls: Bls, monkeypatch: pytest.MonkeyPatch) -> None:
    bls.folders["cu"]["cu.data.1.AllItems"] = lines(VALUES, "CUSR0000SA0\t1947\tM01\t8.9\t", "CUSR0000SA0\t1947\tM01\t18.3\tP", "CUSR0000SA0\t1947\tM02\t9.0\t")
    bls.changed["cu.data.1.AllItems"] = "1/14/2027"
    known = {**bs.surveys(), "cu": {**bs.surveys()["cu"], "printed_twice": 1}}
    monkeypatch.setattr(bs, "surveys", lambda: known)
    assert _load(bls, "cu", again=True)["finished"]
    assert [(r["period"], r["value"], r["notes"]) for r in _rows("SELECT * FROM fact.bls_history('CUSR0000SA0') WHERE year = 1947")] == [
        ("M01", None, "BLS prints 18.3 P and 8.9"), ("M02", Decimal("9.0"), None)]
    known["cu"]["printed_twice"] = 2
    assert "disagree about 1 entries" in _load(bls, "cu", again=True)["problems"]["cu"], "any other number of them still stops the load"


@pytest.mark.db
def test_a_refusal_ends_the_run(database: None, bls: Bls) -> None:
    bls.refuse = "bg"
    found = _load(bls, "bg", "cc", again=True)
    assert "HTTP 403" in found["problems"]["bg"] and "cc" not in found["loaded"] and "cc" not in bls.asked


@pytest.mark.db
def test_the_explorer_finds_and_reads_any_series(database: None, bls: Bls) -> None:
    bls.folders["jt"] = {
        "jt.series": lines("series_id\tseasonal\tdataelement_code\tratelevel_code" + ENDS, "JTS000JOL\tS\tJO\tL\t\t2025\tQ04\t2026\tQ01", "JTS000JOR\tS\tJO\tR\t\t2025\tA01\t2025\tA01"),
        "jt.data.1.AllItems": lines(VALUES, "JTS000JOL\t2025\tQ04\t7\tP", "JTS000JOL\t2025\tQ05\t6\t", "JTS000JOL\t2026\tQ01\t8\t", "JTS000JOR\t2025\tA01\t4.5\t"),
        "jt.dataelement": lines("dataelement_code\tdataelement_text", "JO\tJob openings"),
        "jt.ratelevel": lines("ratelevel_code\tratelevel_text", "L\tLevel - In Thousands", "R\t100% rate"),
        "jt.footnote": lines("footnote_code\tfootnote_text", "P\tPreliminary"),
    }
    assert _load(bls, "cu", "jt", again=True)["finished"]
    with queries.connect_readonly() as conn:
        found = series.find_series(conn, "openings level")["series"]
        assert [(r["id"], r["title"], r["frequency"], r["first_period"], r["last_period"]) for r in found] == [
            ("bls:JTS000JOL:Q", "S, Job openings, Level - In Thousands", "Quarterly", "2025-10-01", "2026-01-01")], "without a title the codes describe it"
        assert [r["id"] for r in series.find_series(conn, "100%")["series"]] == ["bls:JTS000JOR:A"] and series.find_series(conn, "1_0")["series"] == []
        assert [r["id"] for r in series.find_series(conn, "cuur0000saf")["series"]] == ["bls:CUUR0000SAF:M"]
        assert series.find_series(conn, "cpi")["series"][0]["title"].startswith("Consumer prices (CPI), all items"), "our own title and words for the best known ones"
        quarters = series.get_series(conn, "bls:jts000jol:q")
        assert quarters is not None and [(v["period"], v["amount"], v["status"]) for v in quarters["values"]] == [("2026-01-01", 8, None), ("2025-10-01", 7, "Preliminary")], "the year's average is no quarter"
        assert sorted(f["remote_url"].rsplit("/", 1)[-1] for f in quarters["files"]) == ["jt.data.1.AllItems", "jt.series"]
        months = series.get_series(conn, "bls:CUSR0000SA0:M")
        assert months is not None and [(v["period"], v["status"]) for v in months["values"]] == [("2026-10-01", "not published"), ("1947-01-01", None)]
        assert series.get_series(conn, "bls:CUXX:M") is None and series.get_series(conn, "bls:JTS000JOL:M") is None
