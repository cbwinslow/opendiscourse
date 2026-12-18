"""Deterministic clause-level chunks of GovInfo BILLS XML (Phase 8B).

The retained XML member is the authority; ``core.document_chunk`` rows are a
rebuildable derivation of it. Chunking is clause-first: one chunk per section
when it fits the token budget, otherwise the section's lead text plus one chunk
per sub-unit (subsection, paragraph, clause, ...), and only a leaf that is still
too large is split on sentence boundaries (with overlap). Tiny neighbours inside
the same section are merged up to a floor.

Token counts are a whitespace-word approximation, stable across runs and machines.
``char_start``/``char_end`` are offsets into the whitespace-normalised text of the
structural element the chunk came from (the whole element when it was not split);
``xml_id`` and ``xml_xpath`` locate that element in the retained XML.

Entity tagging is out of scope here: no names are resolved and no tags are written.
"""

from __future__ import annotations

import hashlib
import re
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any
from xml.etree import ElementTree

from ..artifact_storage import validate_retained
from ..repositories import bill_chunks as repo
from ..repositories.artifacts import get_current_artifact
from .bill_text import SOURCE_ID, artifact_key

CHUNKER_VERSION = "bill-clauses-v1"
DEFAULT_TOKEN_BUDGET = 1200
DEFAULT_OVERLAP = 150
DEFAULT_MIN_TOKENS = 150

BODY_TAGS = (
    "legis-body",
    "resolution-body",
    "engrossed-amendment-body",
    "amendment-body",
)
CONTAINER_TAGS = frozenset(
    {"division", "title", "subtitle", "part", "subpart", "chapter", "subchapter"}
)
UNIT_TAGS = (
    "section",
    "subsection",
    "paragraph",
    "subparagraph",
    "clause",
    "subclause",
    "item",
    "subitem",
)
STRUCTURAL = CONTAINER_TAGS | frozenset(UNIT_TAGS)
_ABBREVIATIONS = frozenset(
    {"no.", "sec.", "secs.", "stat.", "pub.", "l.", "mr.", "mrs.", "ms.", "dr.", "st.", "etc.",
     "inc.", "corp.", "co.", "vs.", "i.e.", "e.g.", "cong.", "res."}
)  # fmt: skip
_INITIALISM = re.compile(r"^(?:[A-Za-z]\.){1,}$")
_WS = re.compile(r"\s+")


@dataclass
class Chunk:
    """One chunk ready for ``core.document_chunk``."""

    ordinal: int
    text: str
    token_count: int
    checksum_sha256: str
    metadata: dict[str, Any] = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    """Whitespace-word token approximation used for budgets and ``token_count``."""
    return len(text.split())


def _norm(text: str) -> str:
    return _WS.sub(" ", text).strip()


# Elements that run inside a sentence; every other element starts a new text block, so
# adjacent blocks such as <enum>(a)</enum><text>One.</text> never fuse into "(a)One.".
INLINE_TAGS = frozenset(
    {"quote", "short-title", "term", "external-xref", "internal-xref", "act-name",
     "bill-reference", "committee-name", "strong", "italic", "bold", "small-caps",
     "superscript", "subscript", "sub", "sup", "fraction", "entity-name", "official-title-amendment",
     "enacted-by-clause-inline", "inline-quote", "linebreak"}
)  # fmt: skip


def _collect(el: ElementTree.Element, out: list[str]) -> None:
    if el.text:
        out.append(el.text)
    for child in el:
        block = child.tag not in INLINE_TAGS
        if block:
            out.append(" ")
        _collect(child, out)
        if block:
            out.append(" ")
        if child.tail:
            out.append(child.tail)


def _text(el: ElementTree.Element) -> str:
    parts: list[str] = []
    _collect(el, parts)
    return _norm("".join(parts))


def _child_text(el: ElementTree.Element, tag: str) -> str:
    child = el.find(tag)
    return _text(child) if child is not None else ""


def _sentences(text: str) -> list[str]:
    """Split on sentence-ending words, never after abbreviations or initialisms."""
    out: list[str] = []
    current: list[str] = []
    for word in text.split():
        current.append(word)
        low = word.lower()
        if (
            word[-1] in ".!?;"
            and low not in _ABBREVIATIONS
            and not _INITIALISM.match(word)
        ):
            out.append(" ".join(current))
            current = []
    if current:
        out.append(" ".join(current))
    return out


def _split_text(text: str, budget: int, overlap: int) -> list[tuple[str, int, int]]:
    """Pack sentences up to ``budget`` words, carrying ``overlap`` words forward."""
    pieces: list[list[str]] = []
    for sentence in _sentences(text):
        words = sentence.split()
        while len(words) > budget:  # a single over-long sentence: hard split on words
            pieces.append(words[:budget])
            words = words[budget:]
        pieces.append(words)
    chunks: list[list[str]] = []
    current: list[str] = []
    for words in pieces:
        if current and len(current) + len(words) > budget:
            chunks.append(current)
            carry = current[-overlap:] if 0 < overlap < len(current) else []
            current = list(carry) if len(carry) + len(words) <= budget else []
        current = current + words
    if current:
        chunks.append(current)
    result: list[tuple[str, int, int]] = []
    cursor = 0
    for words in chunks:
        chunk_text = " ".join(words)
        start = text.find(chunk_text, max(0, cursor - len(chunk_text)))
        start = start if start >= 0 else cursor
        result.append((chunk_text, start, start + len(chunk_text)))
        cursor = start + len(chunk_text)
    return result


class _Builder:
    def __init__(self, budget: int, overlap: int) -> None:
        self.budget = budget
        self.overlap = overlap
        self.raw: list[Chunk] = []

    def emit(
        self,
        text: str,
        el: ElementTree.Element,
        path: list[str],
        xpath: str,
        section_number: str,
        heading: str,
        *,
        splittable: bool = True,
    ) -> None:
        if not text:
            return
        pieces = (
            _split_text(text, self.budget, self.overlap)
            if estimate_tokens(text) > self.budget and splittable
            else [(text, 0, len(text))]
        )
        for piece, start, end in pieces:
            self.raw.append(
                Chunk(
                    0,
                    piece,
                    estimate_tokens(piece),
                    "",
                    {
                        "path": list(path),
                        "section_number": section_number,
                        "heading": heading,
                        "xml_id": el.get("id", ""),
                        "xml_xpath": xpath,
                        "char_start": start,
                        "char_end": end,
                        "split": len(pieces) > 1,
                    },
                )
            )

    def walk(
        self,
        el: ElementTree.Element,
        parent_path: list[str],
        xpath: str,
        section_number: str,
    ) -> None:
        enum = _child_text(el, "enum")
        label = f"{el.tag}:{enum or '#'}"
        path = parent_path + [label]
        if el.tag == "section":
            section_number = enum
        heading = _child_text(el, "header")
        children = [c for c in el if c.tag in STRUCTURAL]
        if el.tag in CONTAINER_TAGS:
            self._lead(el, path, xpath, section_number, heading, parent_only=True)
            self._descend(children, path, xpath, section_number)
            return
        full = _text(el)
        if estimate_tokens(full) <= self.budget or not children:
            self.emit(full, el, path, xpath, section_number, heading)
            return
        self._lead(el, path, xpath, section_number, heading)
        self._descend(children, path, xpath, section_number)

    def _lead(
        self,
        el: ElementTree.Element,
        path: list[str],
        xpath: str,
        section_number: str,
        heading: str,
        *,
        parent_only: bool = False,
    ) -> None:
        """Emit the element's own text (enum, header, chapeau) excluding structural children."""
        parts = [_text(c) for c in el if c.tag not in STRUCTURAL]
        lead = _norm(" ".join(p for p in parts if p))
        if parent_only and not [c for c in el if c.tag == "text"]:
            return  # a container's enum/header live in the path, not as a chunk
        self.emit(lead, el, path, xpath, section_number, heading)

    def _descend(
        self,
        children: list[ElementTree.Element],
        path: list[str],
        xpath: str,
        section_number: str,
    ) -> None:
        seen: dict[str, int] = {}
        for child in children:
            seen[child.tag] = seen.get(child.tag, 0) + 1
            self.walk(
                child, path, f"{xpath}/{child.tag}[{seen[child.tag]}]", section_number
            )


def _merge(chunks: list[Chunk], budget: int, min_tokens: int) -> list[Chunk]:
    merged: list[Chunk] = []
    for chunk in chunks:
        prev = merged[-1] if merged else None
        if (
            prev is not None
            and not prev.metadata["split"]
            and not chunk.metadata["split"]
            and prev.token_count < min_tokens
            and prev.metadata["section_number"] == chunk.metadata["section_number"]
            and prev.token_count + chunk.token_count <= budget
        ):
            prev.text = f"{prev.text} {chunk.text}"
            prev.token_count = estimate_tokens(prev.text)
            prev.metadata["merged_units"] = prev.metadata.get("merged_units", 1) + 1
            prev.metadata["char_end"] = len(prev.text)
            continue
        merged.append(chunk)
    return merged


def chunk_bill_xml(
    xml: bytes,
    *,
    token_budget: int = DEFAULT_TOKEN_BUDGET,
    overlap: int = DEFAULT_OVERLAP,
    min_tokens: int = DEFAULT_MIN_TOKENS,
) -> list[Chunk]:
    """Chunk one BILLS/BILLRES XML document; raises ValueError if it cannot be parsed."""
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as exc:
        raise ValueError(f"unparseable bill XML: {exc}") from exc
    body = next((el for tag in BODY_TAGS for el in root.iter(tag)), None)
    if body is None:
        raise ValueError(
            "bill XML has no legis-body, resolution-body or amendment body"
        )
    builder = _Builder(token_budget, overlap)
    xpath = f"/{root.tag}/{body.tag}[1]"
    builder._lead(body, [], xpath, "", "")
    builder._descend([c for c in body if c.tag in STRUCTURAL], [], xpath, "")
    chunks = _merge(builder.raw, token_budget, min_tokens)
    seen: set[str] = set()
    for ordinal, chunk in enumerate(chunks):
        chunk.ordinal = ordinal
        digest = hashlib.sha256(chunk.text.encode()).hexdigest()
        chunk.metadata["duplicate_text"] = digest in seen
        if (
            digest in seen
        ):  # keep (document_id, checksum) unique without dropping a chunk
            digest = hashlib.sha256(f"{ordinal}\x1f{chunk.text}".encode()).hexdigest()
        seen.add(hashlib.sha256(chunk.text.encode()).hexdigest())
        chunk.checksum_sha256 = digest
        chunk.metadata["chunker_version"] = CHUNKER_VERSION
    return chunks


def chunk_bills(
    conn: Any,
    *,
    congresses: Sequence[int] | None = None,
    limit: int | None = None,
    rebuild: bool = False,
    token_budget: int = DEFAULT_TOKEN_BUDGET,
    overlap: int = DEFAULT_OVERLAP,
    min_tokens: int = DEFAULT_MIN_TOKENS,
    advance: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Chunk retained GovInfo BILLS XML into ``core.document_chunk``.

    Idempotent: documents that already have chunks are skipped unless ``rebuild``.
    Each member's bytes must match the checksum recorded on its document, so a zip
    that was refreshed after the document was loaded is reported, never chunked.
    Per-document failures are collected and the run continues (result is partial).
    """
    docs = repo.select_documents(conn, congresses, limit, rebuild)
    result: dict[str, Any] = {
        "documents_selected": len(docs),
        "documents_chunked": 0,
        "chunks_written": 0,
        "failures": [],
        "chunker_version": CHUNKER_VERSION,
    }
    groups: dict[tuple[int, int, str], list[dict[str, Any]]] = {}
    for doc in docs:
        groups.setdefault(
            (doc["congress"], doc["session"], doc["bill_type"]), []
        ).append(doc)

    def fail(doc: dict[str, Any], reason: str) -> None:
        result["failures"].append(
            {
                "document_id": str(doc["document_id"]),
                "member": doc["source_member"],
                "reason": reason,
            }
        )
        if advance:
            advance("failed")

    for (congress, session, bill_type), members in groups.items():
        key = artifact_key(congress, session, bill_type)
        artifact = get_current_artifact(key, dataset_id=SOURCE_ID)
        if artifact is None:
            for doc in members:
                fail(doc, f"no usable artifact {key}")
            continue
        try:
            validate_retained(artifact["local_path"], artifact["checksum_sha256"])
            bundle = zipfile.ZipFile(artifact["local_path"])
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            for doc in members:
                fail(doc, f"artifact {key} unreadable: {exc}")
            continue
        with bundle:
            names = {PurePosixPath(n).name: n for n in bundle.namelist()}
            for doc in members:
                member = names.get(doc["source_member"])
                if member is None:
                    fail(doc, "member missing from retained zip")
                    continue
                xml = bundle.read(member)
                if hashlib.sha256(xml).hexdigest() != doc["checksum_sha256"]:
                    fail(
                        doc,
                        "member bytes differ from the document checksum (stale zip)",
                    )
                    continue
                if rebuild and repo.has_embeddings(conn, doc["document_id"]):
                    fail(doc, "chunks have embeddings; rebuild refused")
                    continue
                try:
                    chunks = chunk_bill_xml(
                        xml,
                        token_budget=token_budget,
                        overlap=overlap,
                        min_tokens=min_tokens,
                    )
                except ValueError as exc:
                    fail(doc, str(exc))
                    continue
                base = {
                    "congress": doc["congress"],
                    "bill_type": doc["bill_type"],
                    "bill_number": doc["bill_number"],
                    "version_code": doc["version_code"],
                    "bill_stage": doc["bill_stage"],
                    "source_member": doc["source_member"],
                    "source_artifact_id": str(artifact["artifact_id"]),
                    "source_artifact_sha256": artifact["checksum_sha256"],
                }
                for chunk in chunks:
                    chunk.metadata.update(base)
                result["chunks_written"] += repo.replace_chunks(
                    conn, doc["document_id"], chunks, rebuild=rebuild
                )
                result["documents_chunked"] += 1
                conn.commit()
                if advance:
                    advance(f"chunked {congress}-{session}-{bill_type}")
    return result
