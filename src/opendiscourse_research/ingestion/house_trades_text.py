"""Read the trades out of one electronically filed House periodic transaction report.

The form prints one row per trade followed by labelled lines (filing status, account, description,
location, comments). Every trade carries exactly one filing-status line, which gives an independent
count to check the rows against. Some years print headings in a font whose small capitals are lost, so
``Filing Status:`` can arrive as ``F S:``; both spellings are accepted. The 2014 forms print some capitals as
small letters (a sale is ``s``, a spouse ``sP``), so codes are read in either case.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

_ROW = re.compile(
    r"^(?P<left>.*?\S)?\s+(?P<type>(?i:P|S \(partial\)|S|E))\s+(?P<traded>\d{1,2}/\d{1,2}/\d{4})\s+(?P<notified>\d{1,2}/\d{1,2}/\d{4})\s+"
    r"(?P<amount>(?i:(?:Spouse/DC )?Over)(?: \$[\d,]+)?(?=\s|$)|\$(?:[\d,]+(?:\.\d\d)?|\.\d\d)(?:\s*-\s*(?:\$[\d,]+(?:\.\d\d)?)?)?)(?P<rest>.*)$"
)
_LEFT = re.compile(r"(?:(?P<id>\d{6,})\s+)?(?:(?P<owner>(?i:SP|DC|JT))\s+)?(?P<asset>.*)")
_LABELS = {
    "filing_status": re.compile(r"^\s*(?:filing\s+status|F\s+S)\s*:\s*(.*)$", re.IGNORECASE),
    "held_in": re.compile(r"^\s*(?:subholding\s+of|S\s+O)\s*:\s*(.*)$", re.IGNORECASE),
    "description": re.compile(r"^\s*(?:description|D)\s*:\s*(.*)$", re.IGNORECASE),
    "location": re.compile(r"^\s*(?:location|L)\s*:\s*(.*)$", re.IGNORECASE),
    "comments": re.compile(r"^\s*(?:comments?|C)\s*:\s*(.*)$", re.IGNORECASE),
}
_SKIP = re.compile(r"^\s*(id\s+owner\s+asset|type\s+date|\$200\?|gains\s*>|filing id #|.*Gains >)", re.IGNORECASE)
_END = re.compile(r"^\s*(\* For the complete|asset class details|investment vehicle details|initial public offerings|I\s+P\s+O\s*$|I\s+V\s+D\s*$|A\s+C\s+D\s*$|comments\s*$|C\s*$)", re.IGNORECASE)
_MONEY = r"\$(?:[\d,]+(?:\.\d\d)?|\.\d\d)"
_TAIL = re.compile(rf"^(?P<text>.*?)(?:(?:^|\s+)(?P<amount>{_MONEY}))?\s*$")
_CHECKBOX = re.compile(r"\s*\b(?:gfedcb?|c d e f g|b c d e f g)\b")
_TYPES = {"P": "purchase", "S": "sale", "S (partial)": "sale", "E": "exchange"}


@dataclass
class TradeReport:
    """What one report says; ``trades`` keeps the printed order."""

    readable: bool = False
    filer_status: str | None = None
    seat: str | None = None
    signed_on: date | None = None
    text: str = ""
    expected: int = 0
    trades: list[dict[str, Any]] = field(default_factory=list)

    @property
    def read_status(self) -> str:
        if not self.readable:
            return "scanned"
        cut = any(t["amount_low"] is None or ("-" in t["amount_text"] and t["amount_high"] is None) for t in self.trades)
        if cut or self.expected != len(self.trades):
            return "count_mismatch"
        return "read" if self.trades else "no_trades"


def _day(text: str) -> date | None:
    """A printed date, or None for one that cannot be real (filers type years such as 0202)."""
    try:
        day = datetime.strptime(text, "%m/%d/%Y").replace(tzinfo=UTC).date()
    except ValueError:
        return None
    return day if 2000 <= day.year <= datetime.now(UTC).year + 1 else None


def amount_range(text: str) -> tuple[Decimal | None, Decimal | None]:
    """``$1,001 - $15,000`` as two numbers; ``Over $50,000,000`` has no upper limit.

    ``Spouse/DC Over $1,000,000`` is the form's one open-ended band for what a spouse or dependent child holds.
    """
    values = [Decimal(v.replace("$", "").replace(",", "")) for v in re.findall(_MONEY, text)]
    if not values:
        return None, None
    if "over" in text.lower():
        return values[0], None
    return values[0], values[1] if len(values) > 1 else (None if "-" in text else values[0])


def _finish(raw: dict[str, Any]) -> dict[str, Any]:
    asset = " ".join(_CHECKBOX.sub("", raw["asset"]).split())
    kinds = re.findall(r"\[([A-Za-z0-9]{2})\]", asset)
    ticker = re.findall(r"\(([A-Za-z][A-Za-z.\-/]{0,6})\)(?=\s*(?:\[|$))", asset)
    low, high = amount_range(raw["amount_text"])
    clean = {k: (" ".join(_CHECKBOX.sub("", raw[k]).split()) or None) if raw.get(k) else None for k in _LABELS}
    return {
        **{k: raw[k] for k in ("transaction_id", "owner_code", "transaction_type", "is_partial_sale", "traded_on", "notified_on", "gain_over_200")},
        **clean, "asset": asset, "ticker": ticker[-1].upper() if ticker else None, "asset_type_code": kinds[-1].upper() if kinds else None,
        "amount_text": " ".join(raw["amount_text"].split()).replace(" over", " Over").replace("over ", "Over "), "amount_low": low, "amount_high": high,
    }


def parse_text(text: str) -> TradeReport:
    """Read a report's laid-out text."""
    text = text.replace("\x00", "")
    report = TradeReport(text="\n".join(line.rstrip() for line in text.splitlines() if line.strip()))
    if len(text.split()) < 20:
        return report
    report.readable = True
    if found := re.search(r"state/district:\s*([A-Z]{2}\d{2})", text, re.IGNORECASE):
        report.seat = found[1].upper()
    if found := re.search(r"^\s*status:\s*(\S.*)$", text, re.IGNORECASE | re.MULTILINE):
        report.filer_status = found[1].strip()
    if found := re.search(r"digitally signed:.*?(\d{1,2}/\d{1,2}/\d{4})", text, re.IGNORECASE | re.DOTALL):
        report.signed_on = _day(found[1])
    raw: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    into: str | None = None
    for line in report.text.splitlines():
        if _SKIP.match(line):
            continue
        if _END.match(line):
            current = into = None
            continue
        label = next(((name, m) for name, pattern in _LABELS.items() if (m := pattern.match(line))), None)
        if label:
            into, match = label
            report.expected += into == "filing_status"
            if current is not None:
                current[into] = match[1]
        elif row := _ROW.match(line):
            left = _LEFT.match((row["left"] or "").strip())
            assert left is not None
            rest = row["rest"]
            kind = row["type"].lower().capitalize()
            current = {
                "transaction_id": left["id"], "owner_code": left["owner"].upper() if left["owner"] else None, "asset": left["asset"], "transaction_type": _TYPES[kind],
                "is_partial_sale": kind == "S (partial)", "traded_on": _day(row["traded"]), "notified_on": _day(row["notified"]),
                "amount_text": row["amount"], "gain_over_200": True if "gfedcb" in rest else False if "gfedc" in rest else None,
            }
            raw.append(current)
            into = "asset"
        elif current is not None and into:
            tail = _TAIL.match(_CHECKBOX.sub("", line).strip())
            assert tail is not None
            if into == "asset" and tail["amount"] and current["amount_text"].rstrip().lower().endswith(("-", "over")):
                current["amount_text"] += " " + tail["amount"]
                line = tail["text"]
            current[into] = f"{current[into]} {line.strip()}"
    report.trades = [_finish(item) for item in raw]
    return report


def read_pdf(body: bytes) -> TradeReport:
    """Read one report file; a scanned paper form has no text and comes back as not readable."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(body)) as pdf:
        pages = []
        for page in pdf.pages:
            pages.append(page.extract_text(layout=True) or "" if page.chars else "")
            page.close()
    return parse_text("\n".join(pages))
