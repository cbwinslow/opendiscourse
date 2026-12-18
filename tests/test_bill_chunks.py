"""Unit tests for the deterministic BILLS XML clause chunker (Phase 8B)."""

from __future__ import annotations

import hashlib

import pytest

from opendiscourse_research.ingestion.bill_chunks import (
    CHUNKER_VERSION,
    chunk_bill_xml,
    estimate_tokens,
)

SMALL = b"""<?xml version="1.0"?>
<bill><legis-body>
<section id="S1" section-type="section-one"><enum>1.</enum><header>Short title</header>
<text>This Act may be cited as the <quote><short-title>Test Act</short-title></quote>.</text></section>
<section id="S2"><enum>2.</enum><header>Findings</header>
<subsection id="S2A"><enum>(a)</enum><header>In general</header><text>Congress finds that things happen.</text></subsection>
<subsection id="S2B"><enum>(b)</enum><text>Other findings exist.</text></subsection>
</section>
</legis-body></bill>"""


def test_one_chunk_per_small_section_with_structure_metadata() -> None:
    chunks = chunk_bill_xml(SMALL, token_budget=1200, min_tokens=1)
    assert [c.ordinal for c in chunks] == [0, 1]
    first, second = chunks
    assert first.metadata["section_number"] == "1."
    assert first.metadata["heading"] == "Short title"
    assert first.metadata["xml_id"] == "S1"
    assert first.metadata["path"] == ["section:1."]
    assert "Test Act" in first.text and "  " not in first.text
    assert second.metadata["path"] == ["section:2."]
    assert "Congress finds that things happen." in second.text
    assert first.metadata["chunker_version"] == CHUNKER_VERSION


def test_checksum_is_sha256_of_chunk_text_and_run_is_deterministic() -> None:
    a = chunk_bill_xml(SMALL, min_tokens=1)
    b = chunk_bill_xml(SMALL, min_tokens=1)
    assert [c.checksum_sha256 for c in a] == [c.checksum_sha256 for c in b]
    assert a[0].checksum_sha256 == hashlib.sha256(a[0].text.encode()).hexdigest()


def test_oversize_section_descends_to_subsections_with_full_path() -> None:
    chunks = chunk_bill_xml(SMALL, token_budget=8, overlap=0, min_tokens=1)
    paths = [
        c.metadata["path"] for c in chunks if c.metadata["path"][0] == "section:2."
    ]
    assert ["section:2.", "subsection:(a)"] in paths
    assert ["section:2.", "subsection:(b)"] in paths
    # every subsection chunk keeps its parent section number for search/citation
    assert all(
        c.metadata["section_number"] == "2."
        for c in chunks
        if len(c.metadata["path"]) > 1
    )


def test_leaf_over_budget_splits_on_sentence_boundaries_without_losing_text() -> None:
    sentences = [f"Sentence number {i} says something specific." for i in range(30)]
    xml = (
        "<bill><legis-body><section id='X'><enum>1.</enum><text>"
        + " ".join(sentences)
        + "</text></section></legis-body></bill>"
    ).encode()
    chunks = chunk_bill_xml(xml, token_budget=40, overlap=0, min_tokens=1)
    assert len(chunks) > 1
    assert all(estimate_tokens(c.text) <= 40 for c in chunks)
    joined = " ".join(c.text for c in chunks)
    for s in sentences:
        assert s in joined
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))


def test_tiny_sibling_units_merge_within_section_only() -> None:
    xml = b"""<bill><legis-body><section id="A"><enum>1.</enum>
    <subsection id="A1"><enum>(a)</enum><text>One.</text></subsection>
    <subsection id="A2"><enum>(b)</enum><text>Two.</text></subsection>
    <subsection id="A3"><enum>(c)</enum><text>Three.</text></subsection></section>
    <section id="B"><enum>2.</enum><text>Four.</text></section></legis-body></bill>"""
    chunks = chunk_bill_xml(xml, token_budget=6, overlap=0, min_tokens=4)
    assert [c.metadata["section_number"] for c in chunks] == ["1.", "1.", "2."]
    assert "One." in chunks[0].text and "Two." in chunks[0].text
    assert chunks[1].text.startswith("(c)")
    assert chunks[2].text == "2. Four."


def test_identical_text_chunks_get_distinct_checksums_so_no_chunk_is_dropped() -> None:
    xml = (
        b"<bill><legis-body><section id='A'><text>Same words here.</text></section>"
        b"<section id='B'><text>Same words here.</text></section></legis-body></bill>"
    )
    a, b = chunk_bill_xml(xml, min_tokens=1)
    assert a.text == b.text and a.checksum_sha256 != b.checksum_sha256
    assert b.metadata["duplicate_text"] is True


def test_resolution_body_and_division_title_path_are_supported() -> None:
    xml = b"""<resolution><resolution-body><division id="D"><enum>A</enum><header>Defense</header>
    <title id="T"><enum>I</enum><section id="S"><enum>101.</enum><text>Text here.</text></section></title>
    </division></resolution-body></resolution>"""
    (chunk,) = chunk_bill_xml(xml, min_tokens=1)
    assert chunk.metadata["path"] == ["division:A", "title:I", "section:101."]


def test_bill_without_sections_still_yields_text_and_malformed_xml_raises() -> None:
    xml = b"<bill><legis-body><text>Just text.</text></legis-body></bill>"
    (chunk,) = chunk_bill_xml(xml, min_tokens=1)
    assert chunk.text == "Just text."
    with pytest.raises(ValueError):
        chunk_bill_xml(b"<bill><legis-body>")
    with pytest.raises(ValueError):
        chunk_bill_xml(b"<bill><metadata/></bill>")
