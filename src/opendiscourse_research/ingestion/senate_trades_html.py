"""Pure stdlib HTML parser for U.S. Senate electronic PTR pages (zero extra dependencies).

Preserves every published table column — including ``#`` and ``Comment`` — and keeps the
full row dictionary in ``raw_record``. Mirrors ``house_trades_text.py`` conventions.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from decimal import Decimal
from html.parser import HTMLParser
from typing import Any

_MONEY_RE = re.compile(r"\$\s*([0-9,]+(?:\.[0-9]+)?)")
_MDY_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


@dataclass(frozen=True)
class SenateTradeReport:
    """Parsed content of one electronic Senate PTR HTML page."""

    read_status: str  # 'read' | 'empty' | 'no_table'
    heading_name: str | None
    expected: int
    trades: list[dict[str, Any]]


class _TableParser(HTMLParser):
    """Capture the first HTML table (headers + body rows) and the page ``<h2>`` heading."""

    def __init__(self) -> None:
        super().__init__()
        self.found_table = False
        self._in_table = False
        self._table_done = False
        self._in_row = False
        self._in_cell = False
        self._cell_is_header = False
        self._cell_parts: list[str] = []
        self._current_row: list[str] = []
        self.headers: list[str] = []
        self.rows: list[list[str]] = []
        self._in_h2 = False
        self._h2_parts: list[str] = []
        self.heading: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "h2" and self.heading is None:
            self._in_h2 = True
        elif tag == "table" and not self._table_done and not self._in_table:
            self.found_table = True
            self._in_table = True
        elif self._in_table and tag == "tr":
            self._in_row = True
            self._current_row = []
        elif self._in_row and tag in ("th", "td"):
            self._in_cell = True
            self._cell_is_header = tag == "th"
            self._cell_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_h2:
            self._h2_parts.append(data)
        if self._in_cell:
            self._cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h2" and self._in_h2:
            self._in_h2 = False
            cleaned = " ".join("".join(self._h2_parts).split())
            self.heading = cleaned or None
        elif self._in_cell and tag in ("th", "td"):
            self._in_cell = False
            self._current_row.append(" ".join("".join(self._cell_parts).split()))
        elif self._in_row and tag == "tr":
            self._in_row = False
            if self._current_row:
                if self._cell_is_header and not self.headers:
                    self.headers = self._current_row
                else:
                    self.rows.append(self._current_row)
        elif self._in_table and tag == "table":
            self._in_table = False
            self._table_done = True


def _clean_null(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text or text in ("--", "-"):
        return None
    return text


def parse_mdy_date(raw: str | None) -> datetime.date | None:
    """Parse ``MM/DD/YYYY`` safely; return None when blank or invalid."""
    text = _clean_null(raw)
    if not text:
        return None
    match = _MDY_RE.match(text)
    if not match:
        return None
    try:
        return datetime.date(int(match.group(3)), int(match.group(1)), int(match.group(2)))
    except ValueError:
        return None


def parse_amount_range(raw: str | None) -> tuple[Decimal | None, Decimal | None]:
    """Parse Senate eFD amount ranges without inventing midpoints or upper limits."""
    text = _clean_null(raw)
    if not text:
        return None, None
    amounts = [Decimal(m.replace(",", "")) for m in _MONEY_RE.findall(text)]
    if not amounts:
        return None, None
    if len(amounts) >= 2:
        return amounts[0], amounts[1]
    if "over" in text.lower() or text.rstrip().endswith("-"):
        return amounts[0], None
    return amounts[0], amounts[0]


def normalize_transaction_type(raw: str | None) -> tuple[str, bool]:
    """Return ``(normalized_type, is_partial_sale)`` matching ``fact.senate_trade`` checks."""
    text = (raw or "").strip().lower()
    if "purchase" in text:
        return "purchase", False
    if "sale" in text:
        return "sale", "partial" in text
    if "exchange" in text:
        return "exchange", False
    return "other", False


def parse_ptr_html(html: str | bytes) -> SenateTradeReport:
    """Parse one Senate electronic PTR HTML page into structured trades."""
    text = html.decode("utf-8", errors="replace") if isinstance(html, bytes) else html
    parser = _TableParser()
    parser.feed(text)
    if not parser.found_table or not parser.headers:
        return SenateTradeReport(read_status="no_table", heading_name=parser.heading, expected=0, trades=[])
    if not parser.rows:
        return SenateTradeReport(read_status="empty", heading_name=parser.heading, expected=0, trades=[])

    norm_headers = [h.strip().lower() for h in parser.headers]
    trades: list[dict[str, Any]] = []
    for raw_cells in parser.rows:
        padded = raw_cells + [""] * max(0, len(norm_headers) - len(raw_cells))
        row_map = {parser.headers[i]: padded[i] for i in range(len(parser.headers))}
        low_map = {norm_headers[i]: padded[i] for i in range(len(norm_headers))}

        tx_type_text = _clean_null(low_map.get("type"))
        tx_type, is_partial = normalize_transaction_type(tx_type_text)
        amount_text = _clean_null(low_map.get("amount"))
        amount_low, amount_high = parse_amount_range(amount_text)
        traded_on_text = _clean_null(low_map.get("transaction date"))
        ticker_text = low_map.get("ticker", "").strip() or None

        trades.append(
            {
                "published_row_number": _clean_null(low_map.get("#")),
                "traded_on": parse_mdy_date(traded_on_text),
                "traded_on_text": traded_on_text,
                "owner": _clean_null(low_map.get("owner")),
                "ticker": _clean_null(ticker_text),
                "ticker_text": ticker_text,
                "asset_name": _clean_null(low_map.get("asset name")),
                "asset_type": _clean_null(low_map.get("asset type")),
                "transaction_type": tx_type,
                "transaction_type_text": tx_type_text,
                "is_partial_sale": is_partial,
                "amount_text": amount_text,
                "amount_low": amount_low,
                "amount_high": amount_high,
                "comment": _clean_null(low_map.get("comment")),
                "raw_record": row_map,
            }
        )

    return SenateTradeReport(
        read_status="read" if trades else "empty",
        heading_name=parser.heading,
        expected=len(trades),
        trades=trades,
    )
