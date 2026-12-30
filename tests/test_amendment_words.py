"""The words of Senate amendments, cut out of the Congressional Record by their printed number."""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.artifact_storage import retained_path
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.data_checks import load_checks
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.amendment_words import AmendmentWordsConnector, cut
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.repositories.legislation import register_artifact

RULE = "                                 ______\n"
LIST = f"""
                           TEXT OF AMENDMENTS

  SA 396. Mr. REED submitted an amendment intended to be proposed by
him to the bill S. 1, supra; which was ordered to lie on the table; as follows:

       On page 246, line 4, insert ``health services programs,''.
{RULE}
  SA. 397. Mrs. BOXER proposed an amendment to amendment SA 396
proposed by Mr. Reed to the bill S. 1, supra; as follows:

       Strike lines 1 through 3.
{RULE}

                  A LATER BILL ACT OF 2001
{RULE}"""
GROUP = f"""
                LEVIN (AND McCONNELL) AMENDMENT NO. 170

  Mr. LEVIN (for himself and Mr. McConnell) proposed an amendment to
the bill S. 1, supra; as follows:

       On page 12, line 18, insert ``age''.
{RULE}

                 KERREY AMENDMENTS NOS. 171-172

  Mr. KERREY submitted two amendments intended to be proposed by him to
the bill S. 1, supra; as follows:

                           Amendment No. 171

       On page 14, strike lines 6 through 11.
                                  ____


                           Amendment No. 172

       On page 15, strike line 2.
{RULE}

                      SMITH AMENDMENT NO. 173

  Mr. SMITH proposed an amendment to the bill S. 1, supra; as follows:

                           Amendment No. 173

       On page 16, strike line 9.
"""
DEBATE = """
                           Amendment No. 401

  Mr. REID. Mr. President, I call up amendment No. 401.
  The PRESIDING OFFICER. The clerk will report.
  The legislative clerk read as follows:

       The Senator from Nevada [Mr. Reid] proposes an amendment
     numbered 401.

  Mr. REID. I ask that the reading be dispensed with.
  The amendment is as follows:

       At the end, add the following: ``Sec. 9. Water.''

  Mr. REID. This is about water.

                           amendment no. 402

 (Purpose: To name a building)

       Insert ``the Glenn Building''.

  The PRESIDING OFFICER. The yeas and nays were ordered.

                           Amendment No. 403

  Mr. BYRD. I withdraw it.

                           AMENDMENT NO. 404

  At the request of Ms. Collins, her name was added as a cosponsor of
amendment No. 404.
"""


def _words(page: str) -> dict[str, tuple[str, str]]:
    return {piece.number: (piece.layout, " ".join(piece.words.split())) for piece in cut(page)}


def test_the_numbered_list_is_cut_at_every_number() -> None:
    words = _words(LIST)
    assert set(words) == {"396", "397"}
    assert words["396"][0] == "SA" and words["396"][1].endswith("insert ``health services programs,''.")
    assert words["397"][1].endswith("Strike lines 1 through 3."), "the rule and the title of the next bill are left out"


def test_a_line_of_the_days_list_is_not_the_text() -> None:
    assert cut("\n       SA 68. Mr. KOHL submitted an amendment intended to be\n     proposed by him to the bill S. 420, supra; which was\n     ordered to lie on the table.\n") == []


def test_a_line_of_the_days_list_across_two_printed_pages_is_not_the_text() -> None:
    line = "       SA 762. Mr. BROWN submitted an amendment intended to be\n     proposed by him to the\n\n[[Page S2476]]\n\n     bill S. 2226, supra; which was ordered to lie on the table.\n"
    assert cut(line) == []


def test_a_heading_at_the_left_edge_counts_but_not_one_quoted_in_a_correction() -> None:
    first = "  SA 2413. Ms. ERNST submitted an amendment; as follows:\n\n       Strike section 1.\n\n"
    second = "SA 2414. Ms. WARREN (for herself and Mr. Reed) submitted an amendment; as follows:\n\n       Strike section 30001.\n"
    assert [(p.number, "30001" in p.words) for p in cut(first + second)] == [("2413", False), ("2414", True)]
    note = "SA 2413. Ms. ERNST . . .\n\n ===== END NOTE =====\n\n       Insert section 2.\n"
    [whole] = cut(first + note)
    assert "Insert section 2." in whole.words


def test_an_older_heading_names_one_amendment_or_a_group() -> None:
    words = _words(GROUP)
    assert set(words) == {"170", "171", "172", "173"}
    assert words["170"][0] == "heading" and words["170"][1].endswith("insert ``age''.")
    assert words["171"] == ("floor", "Amendment No. 171 On page 14, strike lines 6 through 11.")
    assert words["172"][1].endswith("On page 15, strike line 2.")
    assert words["173"][0] == "heading" and words["173"][1].endswith("On page 16, strike line 9."), "two headings above one text"


def test_the_shortest_amendment_counts() -> None:
    assert [piece.words.split("\n")[-1].strip() for piece in cut("\n                 Amendment No. 3628\n\n       Strike title 15.\n")] == ["Strike title 15."]


@pytest.mark.parametrize("heading", [
    "                NICKLES (AND INHOFE) AMEMDMENT NO. 3239", "                       KOHL (AND OTHERS) NO. 3239", "                WARNER AMENDMENT. No. 3239",
    "                    [[Page S5239]] Amendment No. 3239", "                             amendment 3239", "  SA 3239.  Mr. REED submitted an amendment; as follows:"])
def test_a_misprinted_heading_still_ends_the_amendment_before(heading: str) -> None:
    first, second = cut(f"\n                 GRAMS AMENDMENT NO. 3238\n\n  Mr. GRAMS proposed an amendment; as follows:\n\n       Strike section 4.\n{RULE}\n{heading}\n\n  It was proposed as follows:\n\n       Strike section 5.\n")
    assert (first.number, second.number) == ("3238", "3239")
    assert first.words.endswith("Strike section 4.") and not first.doubtful


def test_words_that_may_run_on_are_marked() -> None:
    page = "\n                 GRAMS AMENDMENT NO. 5\n\n  Mr. GRAMS proposed an amendment; as follows:\n\n       In amendment No. 3, strike line 2.\n"
    assert [piece.doubtful for piece in cut(page)] == [False], "naming another amendment is not running into it"
    assert [piece.doubtful for piece in cut(page + RULE + "\n[[Page S9]]\n\n       Strike line 3.\n")] == [False], "a rule at the end of a printed page"
    assert [piece.doubtful for piece in cut(page + "\n                 Byrd amendment no. 6\n\n       Strike line 4.\n")] == [True]


def test_a_group_printed_once_says_how_many_share_it() -> None:
    pieces = cut("\n            LOTT AMENDMENTS NOS. 5 THROUGH 7\n\n  Mr. LOTT proposed three amendments to the bill S. 1, supra; as follows:\n\n       Strike section 4 wherever it stands.\n")
    assert [(piece.number, piece.shared_with) for piece in pieces] == [("5", 2), ("6", 2), ("7", 2)]


def test_a_debate_gives_the_words_and_not_the_speeches() -> None:
    words = _words(DEBATE)
    assert set(words) == {"401", "402"}, "a withdrawn amendment and a new cosponsor have no text"
    assert words["401"] == ("read", "At the end, add the following: ``Sec. 9. Water.''")
    assert words["402"] == ("floor", "amendment no. 402 (Purpose: To name a building) Insert ``the Glenn Building''.")


def test_a_vote_after_as_follows_is_not_the_text() -> None:
    page = "\n       Mr. X proposes an amendment numbered 9.\n\n  Mr. X. I ask for the yeas.\n  The result was announced, as follows:\n\n                      [Rollcall Vote No. 263 Leg.]\n\n     Abraham\n     Akaka\n"
    assert cut(page) == []


def _query(statement: str) -> list[tuple[object, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(statement).fetchall()]


@pytest.fixture
def record(tmp_path: Path) -> Iterator[None]:
    """One issue of the Record with a debate and the day's list, and four amendments that Congress.gov links to the debate."""
    issue, path = "CREC-2001-05-09", tmp_path / "CREC-2001-05-09.zip"
    pages = {f"{issue}-pt1-PgS1": DEBATE, f"{issue}-pt1-PgS2": LIST, f"{issue}-pt1-PgH3": LIST.replace("396", "999")}
    with zipfile.ZipFile(path, "w") as out:
        for key, body in pages.items():
            out.writestr(f"{issue}/html/{key}.htm", f"<html><body><pre>{body}</pre></body></html>")
    digest = sha256(path.read_bytes()).hexdigest()
    kept = retained_path(path, digest)
    path.rename(kept)
    with cloned_database():
        sync_inventory()
        artifact = register_artifact("govinfo.congressional_record", "https://example.test/issue.zip", str(kept), f"govinfo-crec/{issue}", status="loaded",
                                     checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)
        with connect() as conn:
            for key in pages:
                conn.execute("INSERT INTO core.document (document_type, source_key, title, artifact_id) VALUES ('govinfo_crec_granule', %s, 'A page', %s)", (key, artifact["artifact_id"]))
            links = {"401": "pt1-PgS1", "402": "pt2-PgS1", "396": "pt1-PgS1", "403": "pt1-PgS1", "999": "pt1-PgS2"}  # 402: part 2 at Congress.gov, part 1 at GovInfo
            for number, page in links.items():
                conn.execute(
                    "INSERT INTO core.amendment_text (amendment_congress, amendment_type, amendment_number, entry, url, source_artifact_id) VALUES (107, 'SAMDT', %s, 1, %s, %s)",
                    (number, f"https://www.congress.gov/107/crec/2001/05/09/{issue}-{page}.htm", artifact["artifact_id"]))
            conn.commit()
        yield


def _load() -> dict[str, object]:
    connector = AmendmentWordsConnector(107)
    run_connector(connector)
    return connector.result


@pytest.mark.db
def test_words_come_from_the_linked_page_or_from_elsewhere_that_day(record: None) -> None:
    result = _load()
    assert (result["amendments"], result["with_words"], result["not_found"], result["pages_not_held"]) == (5, 3, ["403", "999"], [])
    stored = _query("SELECT amendment_number, layout, on_linked_page, page_key, words IS NOT NULL FROM core.amendment_words ORDER BY 1")
    assert stored == [
        ("396", "SA", False, "CREC-2001-05-09-pt1-PgS2", True), ("401", "read", True, "CREC-2001-05-09-pt1-PgS1", True),
        ("402", "floor", True, "CREC-2001-05-09-pt1-PgS1", True), ("403", None, True, "CREC-2001-05-09-pt1-PgS1", False),
        ("999", None, True, "CREC-2001-05-09-pt1-PgS2", False)], "a House page is never searched, and what is not found is remembered"


@pytest.mark.db
def test_a_rerun_replaces_the_congress_and_the_check_names_what_is_missing(record: None) -> None:
    [check] = [c for c in load_checks() if c.id == "amendment-words-complete"]
    assert _query(check.sql) == [], "nothing to say before the first load"
    _load()
    first = _query("SELECT * FROM core.amendment_words ORDER BY 3, 4")
    _load()
    assert _query("SELECT * FROM core.amendment_words ORDER BY 3, 4") == first
    assert _query(check.sql) == [("Congress 107", "5 amendments with a page, 0 not looked for, 2 not found")]
    with connect() as conn:
        conn.execute("DELETE FROM core.amendment_words WHERE amendment_number = '401'")
        conn.commit()
    assert _query(check.sql) == [("Congress 107", "5 amendments with a page, 1 not looked for, 2 not found")]


@pytest.mark.db
def test_an_amendment_whose_page_the_issue_does_not_have_is_found_elsewhere_that_day(record: None) -> None:
    with connect() as conn:
        conn.execute("UPDATE core.amendment_text SET url = replace(url, 'pt1-PgS1', 'pt1-PgS777') WHERE amendment_number = '396'")
        conn.execute("UPDATE core.amendment_text SET url = replace(url, '2001-05-09-pt1-PgS1', '2001-05-10-pt1-PgS1') WHERE amendment_number = '401'")
        conn.commit()
    result = _load()
    assert result["pages_not_held"] == ["CREC-2001-05-09-pt1-PgS777", "CREC-2001-05-10-pt1-PgS1"]
    stored = _query("SELECT amendment_number, on_linked_page, page_key, words IS NOT NULL FROM core.amendment_words WHERE amendment_number IN ('396', '401') ORDER BY 1")
    assert stored == [("396", False, "CREC-2001-05-09-pt1-PgS2", True), ("401", True, "CREC-2001-05-10-pt1-PgS1", False)], "another day is not searched"


def test_congresses_without_linked_pages_are_refused() -> None:
    with pytest.raises(ValueError, match="from the 104th Congress on"):
        AmendmentWordsConnector(103)
