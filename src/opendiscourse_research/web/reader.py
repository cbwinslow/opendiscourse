"""Shared legal citation tokenizer for the extensible Explorer reader (Phase 3).

Provides one canonical, tested place to recognize legal references inside bill
text, CRS summaries, and AI briefs so downstream modules (bill dossiers, the
Wikipedia-style Legal Document Reader, hover tooltips, and ``brief.py``) never
duplicate regexes.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

# Ordered from most specific to broader patterns so overlapping matches resolve cleanly.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "usc",
        re.compile(
            r"\b(?P<title>\d{1,2})\s+U\.?\s?S\.?\s?C\.?\s+(?:§+|sec(?:tion)?\.?)\s*(?P<section>[0-9]+[A-Za-z0-9\-]*(?:\([a-zA-Z0-9]+\))*)",
            re.IGNORECASE,
        ),
    ),
    (
        "cfr",
        re.compile(
            r"\b(?P<title>\d{1,2})\s+C\.?\s?F\.?\s?R\.?\s+(?:§+|sec(?:tion)?\.?)?\s*(?P<section>[0-9]+(?:\.[0-9]+)*[A-Za-z0-9\-]*)",
            re.IGNORECASE,
        ),
    ),
    (
        "public_law",
        re.compile(
            r"\b(?:Pub(?:lic)?\.?\s*L(?:aw)?\.?)\s*(?:No\.?\s*)?(?P<congress>\d{2,3})\s*[-–]\s*(?P<number>\d{1,5})\b",
            re.IGNORECASE,
        ),
    ),
    (
        "bill",
        re.compile(
            r"(?<![A-Za-z]\.)\b(?P<kind>H\.?\s*R\.?|S\.?|H\.?\s*J\.?\s*Res\.?|S\.?\s*J\.?\s*Res\.?|H\.?\s*Con\.?\s*Res\.?|S\.?\s*Con\.?\s*Res\.?|H\.?\s*Res\.?|S\.?\s*Res\.?)\s+(?P<number>\d{1,5})\b"
        ),
    ),
)

_BILL_TYPE_MAP = {
    "hr": "hr",
    "s": "s",
    "hjres": "hjres",
    "sjres": "sjres",
    "hconres": "hconres",
    "sconres": "sconres",
    "hres": "hres",
    "sres": "sres",
}


@dataclass(frozen=True)
class CitationSpan:
    """One recognized legal reference inside a piece of text."""

    kind: str
    text: str
    start: int
    end: int
    canonical_key: str
    label: str = ""
    tooltip: str = ""
    href: str | None = None
    external_url: str | None = None


def _ordinal(number: str) -> str:
    """``103`` becomes ``103rd``, the form congress.gov uses in its addresses."""
    n = int(number)
    suffix = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _normalize_bill_kind(raw: str) -> str:
    compact = re.sub(r"[^a-z]", "", raw.lower())
    return _BILL_TYPE_MAP.get(compact, compact)


def _build_span(kind: str, match: re.Match[str], *, congress: int | None = None) -> CitationSpan:
    text = match.group(0)
    if kind == "usc":
        title = match.group("title")
        section = match.group("section")
        key = f"usc:{title}:{section}"
        base_section = re.match(r"[0-9]+[A-Za-z\-]*", section)
        lii_sec = base_section.group(0) if base_section else section
        return CitationSpan(
            kind=kind,
            text=text,
            start=match.start(),
            end=match.end(),
            canonical_key=key,
            label="U.S. Code",
            tooltip=f"United States Code, Title {title}, Section {section} — codified federal statute.",
            href=None,
            external_url=f"https://www.law.cornell.edu/uscode/text/{title}/{lii_sec}",
        )
    if kind == "cfr":
        title = match.group("title")
        section = match.group("section")
        key = f"cfr:{title}:{section}"
        return CitationSpan(
            kind=kind,
            text=text,
            start=match.start(),
            end=match.end(),
            canonical_key=key,
            label="Code of Federal Regulations",
            tooltip=f"CFR Title {title}, Section {section} — federal agency regulation.",
            href=None,
            external_url=f"https://www.law.cornell.edu/cfr/text/{title}/{section}",
        )
    if kind == "public_law":
        law_congress = match.group("congress")
        number = match.group("number")
        key = f"pl:{law_congress}-{number}"
        return CitationSpan(
            kind=kind,
            text=text,
            start=match.start(),
            end=match.end(),
            canonical_key=key,
            label="Public Law",
            tooltip=f"Public Law {law_congress}-{number} — enacted federal statute from the {_ordinal(law_congress)} Congress.",
            href=f"/law/{law_congress}-{number}",
            external_url=f"https://www.congress.gov/public-laws/{_ordinal(law_congress)}-congress",
        )
    bill_type = _normalize_bill_kind(match.group("kind"))
    number = match.group("number")
    key = f"bill:{congress}:{bill_type}:{number}" if congress else f"bill:{bill_type}:{number}"
    href = f"/bill/{congress}/{bill_type}/{number}" if congress else None
    congress_note = f" ({_ordinal(str(congress))} Congress)" if congress else ""
    return CitationSpan(
        kind=kind,
        text=text,
        start=match.start(),
        end=match.end(),
        canonical_key=key,
        label="Federal Bill",
        tooltip=f"Congressional bill {text.strip()}{congress_note}. Click to inspect the dossier when linked.",
        href=href,
        external_url=None,
    )


def extract_citations(text: str, *, congress: int | None = None) -> list[CitationSpan]:
    """Return non-overlapping legal citations in reading order."""
    if not text:
        return []
    candidates: list[CitationSpan] = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            candidates.append(_build_span(kind, match, congress=congress))

    # Prefer earlier start, then longer match; drop overlaps.
    candidates.sort(key=lambda s: (s.start, -(s.end - s.start)))
    accepted: list[CitationSpan] = []
    last_end = -1
    for span in candidates:
        if span.start >= last_end:
            accepted.append(span)
            last_end = span.end
    return accepted


def tokenize_legal_text(text: str, *, congress: int | None = None) -> list[dict[str, Any]]:
    """Split ``text`` into plain-text and citation tokens ready for UI highlighting."""
    spans = extract_citations(text, congress=congress)
    if not spans:
        return [{"kind": "text", "text": text}] if text else []
    tokens: list[dict[str, Any]] = []
    cursor = 0
    for span in spans:
        if span.start > cursor:
            tokens.append({"kind": "text", "text": text[cursor : span.start]})
        tokens.append(asdict(span))
        cursor = span.end
    if cursor < len(text):
        tokens.append({"kind": "text", "text": text[cursor:]})
    return tokens
