"""Deterministic statutory citation and dollar-amount extractors for bill clauses (Phase 8D).

Extracts explicit, unambiguous references from ``core.document_chunk`` bill text:
- U.S. Code citations (e.g. ``42 U.S.C. 1395``, ``26 U.S.C. § 501(c)(3)``)
- Public Law citations (e.g. ``Public Law 117-58``, ``Pub. L. 118-50``)
- Dollar appropriation amounts (e.g. ``$500,000,000``, ``$2.5 billion``)

Zero name-matching, zero probabilistic guessing, zero external dependencies.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

_USC_RE = re.compile(
    r"\b(\d{1,2})\s+U\.?\s*S\.?\s*C\.?\s*(?:§+\s*|sec(?:tion)?\.?\s*)?(\d+[a-zA-Z0-9\-]*(?:\([a-zA-Z0-9]+\))*)",
    re.IGNORECASE,
)
_PUBLAW_RE = re.compile(
    r"\bPub(?:lic)?\.?\s*L(?:aw)?\.?\s*(?:No\.?\s*)?(\d{1,3})[-–](\d{1,4})\b",
    re.IGNORECASE,
)
_DOLLAR_RE = re.compile(
    r"\$\s*([\d,]+(?:\.\d+)?)(?:\s+(trillion|billion|million|thousand))?\b",
    re.IGNORECASE,
)

_MULTIPLIERS: dict[str, Decimal] = {
    "thousand": Decimal(1000),
    "million": Decimal(1000000),
    "billion": Decimal(1000000000),
    "trillion": Decimal(1000000000000),
}


@dataclass(frozen=True)
class ClauseCitation:
    """One deterministic citation or dollar amount extracted from a bill clause."""

    citation_type: str  # "usc" | "public_law" | "dollar_amount"
    raw_citation: str
    normalized_citation: str
    amount_usd: Decimal | None = None


def extract_usc_citations(text: str) -> list[ClauseCitation]:
    """Extract deduplicated U.S. Code citations in document order."""
    seen: set[str] = set()
    out: list[ClauseCitation] = []
    for match in _USC_RE.finditer(text or ""):
        title, section = match.group(1), match.group(2)
        norm = f"{title} U.S.C. {section}"
        if norm in seen:
            continue
        seen.add(norm)
        out.append(
            ClauseCitation(
                citation_type="usc",
                raw_citation=match.group(0).strip(),
                normalized_citation=norm,
            )
        )
    return out


def extract_public_law_citations(text: str) -> list[ClauseCitation]:
    """Extract deduplicated Public Law citations in document order."""
    seen: set[str] = set()
    out: list[ClauseCitation] = []
    for match in _PUBLAW_RE.finditer(text or ""):
        congress, law_num = match.group(1), match.group(2)
        norm = f"Pub. L. {congress}-{law_num}"
        if norm in seen:
            continue
        seen.add(norm)
        out.append(
            ClauseCitation(
                citation_type="public_law",
                raw_citation=match.group(0).strip(),
                normalized_citation=norm,
            )
        )
    return out


def extract_dollar_amounts(text: str) -> list[ClauseCitation]:
    """Extract deduplicated dollar amounts with exact USD normalization."""
    seen: set[tuple[str, Decimal]] = set()
    out: list[ClauseCitation] = []
    for match in _DOLLAR_RE.finditer(text or ""):
        raw_num = match.group(1).replace(",", "")
        unit = (match.group(2) or "").lower()
        try:
            base = Decimal(raw_num)
        except InvalidOperation:
            base = None
        if base is None:
            continue
        amount = base * _MULTIPLIERS.get(unit, Decimal(1))
        norm = f"${amount:,.2f}"
        key = (norm, amount)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            ClauseCitation(
                citation_type="dollar_amount",
                raw_citation=match.group(0).strip(),
                normalized_citation=norm,
                amount_usd=amount,
            )
        )
    return out


def extract_clause_citations(text: str) -> list[ClauseCitation]:
    """Run all deterministic extractors (U.S.C., Public Law, dollar amounts) on a clause."""
    return (
        extract_usc_citations(text)
        + extract_public_law_citations(text)
        + extract_dollar_amounts(text)
    )
