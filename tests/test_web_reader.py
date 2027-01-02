"""Unit tests for the shared legal citation tokenizer (Phase 3 foundation)."""

from __future__ import annotations

from opendiscourse_research.web.reader import extract_citations, tokenize_legal_text


def test_extract_citations_recognizes_core_federal_references() -> None:
    sample = (
        "Amends 42 U.S.C. § 1395x(a) and 21 CFR 1308.11 pursuant to Pub. L. 117-169 "
        "and companion bill H.R. 1 or S. 240."
    )
    found = extract_citations(sample, congress=119)
    assert [(c.kind, c.canonical_key) for c in found] == [
        ("usc", "usc:42:1395x(a)"),
        ("cfr", "cfr:21:1308.11"),
        ("public_law", "pl:117-169"),
        ("bill", "bill:119:hr:1"),
        ("bill", "bill:119:s:240"),
    ]
    assert found[2].href == "/law/117-169"
    assert found[3].href == "/bill/119/hr/1"


def test_tokenize_legal_text_preserves_full_text_roundtrip() -> None:
    sample = "See Pub. L. 118-50 and H.R. 815 for details."
    tokens = tokenize_legal_text(sample, congress=118)
    assert "".join(tok["text"] for tok in tokens) == sample
    assert [tok["kind"] for tok in tokens] == ["text", "public_law", "text", "bill", "text"]


def test_extract_citations_handles_empty_and_plain_text() -> None:
    assert extract_citations("") == []
    assert tokenize_legal_text("Just ordinary prose.") == [{"kind": "text", "text": "Just ordinary prose."}]


def test_extract_citations_includes_tooltips_and_official_links() -> None:
    found = extract_citations("See 42 U.S.C. § 1395x(a) and 21 CFR 1308.11 and Pub. L. 117-169.")
    assert found[0].label == "U.S. Code"
    assert found[0].external_url == "https://www.law.cornell.edu/uscode/text/42/1395x"
    assert "United States Code" in found[0].tooltip
    assert found[1].external_url == "https://www.law.cornell.edu/cfr/text/21/1308.11"
    assert found[2].external_url == "https://www.congress.gov/public-laws/117th-congress"


def test_congress_ordinals_and_law_numbers() -> None:
    url = lambda text: extract_citations(text)[0].external_url
    assert url("Pub. L. 103-322").endswith("/103rd-congress")
    assert url("Pub. L. No. 111-148").endswith("/111th-congress")
    assert url("Public Law 101-336").endswith("/101st-congress")


def test_supreme_court_reports_are_not_senate_bills() -> None:
    assert extract_citations("See 410 U.S. 113 (1973).", congress=119) == []


def test_api_reader_tokenize_endpoint() -> None:
    from contextlib import contextmanager

    from fastapi.testclient import TestClient

    from opendiscourse_research.web import api

    @contextmanager
    def unused_conn():
        yield None

    client = TestClient(api.create_app(conn_factory=unused_conn))
    resp = client.post("/api/reader/tokenize", json={"text": "Amends H.R. 1 and Pub. L. 118-50.", "congress": 119})
    assert resp.status_code == 200
    body = resp.json()
    assert body["congress"] == 119
    assert [t["kind"] for t in body["tokens"]] == ["text", "bill", "text", "public_law", "text"]
    assert body["tokens"][1]["href"] == "/bill/119/hr/1"
