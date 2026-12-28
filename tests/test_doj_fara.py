"""Unit tests for the ``doj.fara`` parser and connector."""

from __future__ import annotations

import datetime
from uuid import uuid4

from opendiscourse_research.ingestion.doj_fara import (
    SOURCE_ID,
    DojFaraConnector,
    parse_row,
)


def test_parse_row_registrant_valid_dates() -> None:
    sid = uuid4()
    tup, shifted = parse_row(
        "registrants",
        sid,
        1,
        {
            "Registration Number": "7812",
            "Registration Date": "12/11/2026",
            "Termination Date": "",
            "Name": "Rulon & White",
            "Business Name": "",
            "Address 1": "1717 K St NW",
            "Address 2": "",
            "City": " Washington ",
            "State": "DC",
            "Zip": "20006 ",
        },
    )
    assert shifted is False
    assert tup[2] == "7812"
    assert tup[3] == datetime.date(2026, 12, 11)
    assert tup[4] is None
    assert tup[9] == "Washington"
    assert tup[-1] is None


def test_parse_row_foreign_principal_preserves_shifted_quote_row() -> None:
    sid = uuid4()
    tup, shifted = parse_row(
        "foreign_principals",
        sid,
        736,
        {
            "Foreign Principal Termination Date": "",
            "Foreign Principal": "Broken Quote",
            "Foreign Principal Registration Date": "UKRAINE",
            "Country/Location Represented": "2244",
            "Registration Number": "01/01/2020",
            "Registrant Date": "SIC Group USA LLC",
            "Registrant Name": "123 Main St",
            "Address 1": "",
            "Address 2": "",
            "City": "DC",
            "State": "",
            "Zip": "",
        },
    )
    assert shifted is True
    assert tup[4] is None  # invalid date becomes NULL instead of crashing
    assert tup[7] is None
    assert "UKRAINE" in (tup[-1] or "")


def test_connector_source_id() -> None:
    assert DojFaraConnector.source_id == SOURCE_ID
