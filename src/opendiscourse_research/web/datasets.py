"""Polymorphic dataset browser backend for the read-only Investigative Explorer.

Unifies datasets from multiple sources behind a single ``DatasetCard`` /
``DatasetDetail`` shape so the web UI (and future MCP tools or CLI views) can
search, filter, inspect metadata, and preview ingested tables without knowing
each source's storage format:

- ``internal``: warehouse datasets documented in ``inventory/`` (sources,
  roadmap, candidates, charters, field lists, and ``docs/datasets/`` guides),
  enriched with live load/check status when PostgreSQL is reachable.
- ``published``: federal agency catalogs loaded into ``catalog.published_dataset``
  via ``PublishedDatasetsConnector`` / ``scripts/search_catalogs.py``.

Future phases plug additional adapters (Congress.gov, GovInfo, FRED, CBO,
FBI CDE, BEA, BLS, Treasury Fiscal Data) into ``DatasetAdapter`` without
changing API routes or frontend rendering.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

import psycopg
from psycopg import sql

from ..dataset_board import ROOT
from ..find_dataset import STATES, _entries, _guides
from .queries import ReadOnlyConnection

ALLOWED_PREVIEW_SCHEMAS = frozenset({"core", "fact", "mart", "catalog"})
_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")
_STATUS_ORDER = {
    "stored": 0,
    "partial": 1,
    "done": 2,
    "registered": 3,
    "ready": 4,
    "needs_contract": 5,
    "needs_source": 6,
    "gated": 7,
    "published": 8,
    "candidate": 9,
    "excluded": 10,
}


@dataclass(frozen=True)
class DatasetCard:
    """Normalized summary row rendered uniformly by the dataset browser UI."""

    uid: str
    kind: str
    id: str
    title: str
    summary: str
    status: str
    status_label: str
    source_group: str
    publisher: str = ""
    modified: str = ""
    years: str = ""
    formats: list[str] = field(default_factory=list)
    join_keys: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    field_count: int = 0
    has_preview: bool = False
    url: str | None = None


class DatasetAdapter(Protocol):
    """Extension seam for plugging new dataset sources into the browser."""

    kind: str

    def list_cards(
        self,
        conn: ReadOnlyConnection | None,
        *,
        q: str = "",
        status: str = "",
        catalog: str = "",
        join_key: str = "",
        root: Path = ROOT,
    ) -> tuple[list[DatasetCard], list[str]]:
        """Return matching normalized cards and any explicit user-facing warnings."""

    def get_detail(
        self,
        conn: ReadOnlyConnection | None,
        dataset_id: str,
        *,
        root: Path = ROOT,
    ) -> dict[str, Any] | None:
        """Return full normalized detail for ``dataset_id``, or ``None`` if absent."""


@dataclass(frozen=True)
class CardSummary:
    """Counts over everything that matches, for a source too large to load into memory."""

    total: int = 0
    statuses: Counter[str] = field(default_factory=Counter)
    catalogs: Counter[str] = field(default_factory=Counter)
    join_keys: Counter[str] = field(default_factory=Counter)
    warnings: list[str] = field(default_factory=list)


@runtime_checkable
class PagedDatasetAdapter(Protocol):
    """A source the database counts and pages itself; all its cards have status ``published``."""

    kind: str

    def summarize(
        self, conn: ReadOnlyConnection | None, *, q: str = "", status: str = "", catalog: str = "", join_key: str = ""
    ) -> CardSummary:
        """Count all matching entries."""

    def page(
        self, conn: ReadOnlyConnection | None, *, q: str = "", catalog: str = "", join_key: str = "", limit: int, offset: int
    ) -> list[DatasetCard]:
        """Return one page of matching entries."""

    def get_detail(self, conn: ReadOnlyConnection | None, dataset_id: str, *, root: Path = ROOT) -> dict[str, Any] | None:
        """Return full normalized detail for ``dataset_id``, or ``None`` if absent."""


def _json_safe(value: Any) -> Any:
    """Convert database values into clean JSON-serializable primitives."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)  # a float would change long amounts
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)  # JSON has no NaN or infinity
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<{len(value)} bytes>"
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _safe_http_url(url: str | None) -> str | None:
    if url and re.match(r"^https?://", url, re.IGNORECASE):
        return url
    return None


def _tokens(q: str) -> list[str]:
    return [part.lower() for part in re.findall(r"[a-zA-Z0-9]+", q)]


def _matches(text: str, terms: list[str]) -> bool:
    if not terms:
        return True
    hay = text.lower()
    return all(term in hay for term in terms)


def _table_list(entry: dict[str, Any]) -> list[str]:
    seen: dict[str, None] = {}
    for f in entry.get("fields") or []:
        for tbl in f.get("tables") or []:
            seen[tbl] = None
    return list(seen)


def _previewable_tables(tables: list[str]) -> list[str]:
    out = []
    for ref in tables:
        if "." not in ref:
            continue
        schema, table = ref.split(".", 1)
        if schema in ALLOWED_PREVIEW_SCHEMAS and _IDENT.match(table):
            out.append(ref)
    return out


class InternalDatasetAdapter:
    """Adapter over checked-in ``inventory/`` metadata, guides, and live load status."""

    kind = "internal"

    def list_cards(
        self,
        conn: ReadOnlyConnection | None,
        *,
        q: str = "",
        status: str = "",
        catalog: str = "",
        join_key: str = "",
        root: Path = ROOT,
    ) -> tuple[list[DatasetCard], list[str]]:
        if catalog and catalog != "internal":
            return [], []
        if join_key:
            return [], []
        terms = _tokens(q)
        cards: list[DatasetCard] = []
        try:
            entries = _entries(root)
        except FileNotFoundError:
            return [], ["Repository inventory/ files are not present in this installation."]
        for entry in entries:
            state = str(entry.get("state") or "registered")
            if status and state != status:
                continue
            tables = _table_list(entry)
            previewable = _previewable_tables(tables)
            field_names = " ".join(f["name"] for f in entry.get("fields") or [])
            haystack = f"{entry['id']} {entry['title']} {entry.get('about', '')} {field_names} {' '.join(tables)}"
            if not _matches(haystack, terms):
                continue
            summary = str(entry.get("about") or "")
            if len(summary) > 220:
                summary = summary[:217].rstrip() + "..."
            cards.append(
                DatasetCard(
                    uid=f"internal:{entry['id']}",
                    kind="internal",
                    id=entry["id"],
                    title=entry["title"],
                    summary=summary,
                    status=state,
                    status_label=STATES.get(state, state),
                    source_group="internal",
                    publisher=entry["id"].split(".")[0],
                    tables=tables,
                    field_count=len(entry.get("fields") or []),
                    has_preview=bool(previewable),
                )
            )
        return cards, []

    def _load_state(self, conn: ReadOnlyConnection | None, dataset_id: str) -> dict[str, Any] | None:
        if conn is None:
            return None
        try:
            row = conn.execute(
                """
                SELECT
                  max(finished_at) FILTER (WHERE status IN ('succeeded', 'partial')) AS loaded_at,
                  (array_agg(status ORDER BY started_at DESC))[1] AS last_status,
                  count(*) AS run_count
                FROM ingest.run
                WHERE dataset_id = %s
                """,
                (dataset_id,),
            ).fetchone()
            checks = conn.execute(
                """
                SELECT DISTINCT ON (check_id) check_id, status, problem_count, checked_at
                FROM ingest.data_check
                WHERE dataset_id = %s
                ORDER BY check_id, checked_at DESC
                """,
                (dataset_id,),
            ).fetchall()
        except psycopg.errors.UndefinedTable:
            if isinstance(conn, psycopg.Connection):
                conn.rollback()
            return None
        if not row or (not row["run_count"] and not checks):
            return None
        return {
            "loaded_at": _json_safe(row["loaded_at"]),
            "last_status": row["last_status"],
            "run_count": int(row["run_count"] or 0),
            "checks": [_json_safe(dict(c)) for c in checks],
        }

    def get_detail(
        self,
        conn: ReadOnlyConnection | None,
        dataset_id: str,
        *,
        root: Path = ROOT,
    ) -> dict[str, Any] | None:
        entries = _entries(root)
        entry = next((e for e in entries if e["id"] == dataset_id), None)
        if entry is None:
            return None
        tables = _table_list(entry)
        explained = {t for t in tables if not t.startswith("stage.")}
        guides = _guides(root)
        matching_guides = [
            {"path": g["path"], "title": g["title"]}
            for g in guides
            if g["stem"] == dataset_id or (explained and len(g["tables"] & explained) * 2 > len(explained))
        ][:5]
        state = str(entry.get("state") or "registered")
        return {
            "uid": f"internal:{dataset_id}",
            "kind": "internal",
            "id": dataset_id,
            "title": entry["title"],
            "summary": entry.get("about") or "",
            "status": state,
            "status_label": STATES.get(state, state),
            "source_group": "internal",
            "publisher": dataset_id.split(".")[0],
            "modified": "",
            "years": "",
            "licence": "",
            "access": "local warehouse",
            "formats": ["postgresql"],
            "join_keys": [],
            "tables": tables,
            "previewable_tables": _previewable_tables(tables),
            "fields": [
                {
                    "name": f["name"],
                    "status": f["status"],
                    "tables": f["tables"],
                }
                for f in entry.get("fields") or []
            ],
            "guides": matching_guides,
            "load_state": self._load_state(conn, dataset_id),
            "url": None,
            "file_urls": [],
            "raw_metadata": None,
        }


class PublishedDatasetAdapter:
    """Adapter over federal publisher DCAT-US catalogs in ``catalog.published_dataset``."""

    kind = "published"

    @staticmethod
    def _where(q: str, catalog: str, join_key: str) -> tuple[str, dict[str, Any]]:
        """One filter for the count, the facets and the page, so they cannot disagree."""
        clauses = ["removed_at IS NULL"]
        params: dict[str, Any] = {}
        terms = _tokens(q)
        if terms:
            clauses.append("search @@ to_tsquery('english', %(query)s)")
            params["query"] = " & ".join(f"{t}:*" for t in terms)
        if catalog:
            clauses.append("catalog = %(catalog)s")
            params["catalog"] = catalog
        if join_key:
            clauses.append("join_keys @> %(keys)s::text[]")
            params["keys"] = [join_key]
        return " AND ".join(clauses), params

    def summarize(
        self,
        conn: ReadOnlyConnection | None,
        *,
        q: str = "",
        status: str = "",
        catalog: str = "",
        join_key: str = "",
    ) -> CardSummary:
        """Count every matching entry in the database, never only the ones on the page."""
        if status and status != "published":
            return CardSummary()
        if conn is None:
            return CardSummary(warnings=["Database connection is unavailable; published agency catalogs cannot be listed."])
        where, params = self._where(q, catalog, join_key)
        try:
            catalogs = conn.execute(
                f"SELECT catalog AS name, count(*) AS found FROM catalog.published_dataset WHERE {where} GROUP BY catalog", params
            ).fetchall()
            keys = conn.execute(
                "SELECT k.name, count(*) AS found FROM catalog.published_dataset, unnest(join_keys) AS k(name) "
                f"WHERE {where} GROUP BY k.name",
                params,
            ).fetchall()
        except psycopg.errors.UndefinedTable:
            if isinstance(conn, psycopg.Connection):
                conn.rollback()
            return CardSummary(warnings=[(
                "The agencies' dataset lists are not in this database yet. "
                "Upgrade migrations, then run `research-db load-dataset-lists`."
            )])
        by_catalog = Counter({str(r["name"]): int(r["found"]) for r in catalogs})
        return CardSummary(
            total=sum(by_catalog.values()),
            statuses=Counter({"published": sum(by_catalog.values())}) if by_catalog else Counter(),
            catalogs=by_catalog,
            join_keys=Counter({str(r["name"]): int(r["found"]) for r in keys}),
        )

    def page(
        self,
        conn: ReadOnlyConnection | None,
        *,
        q: str = "",
        catalog: str = "",
        join_key: str = "",
        limit: int,
        offset: int,
    ) -> list[DatasetCard]:
        """Return one page of matching entries, in an order that never changes between pages."""
        if conn is None:
            return []
        where, params = self._where(q, catalog, join_key)
        rows = conn.execute(
            f"""
            SELECT catalog, record_key, title, publisher, description, modified, years,
                   page_url, file_urls, formats, join_keys
            FROM catalog.published_dataset
            WHERE {where}
            ORDER BY modified DESC NULLS LAST, cardinality(join_keys) DESC, title, catalog, record_key
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            {**params, "limit": limit, "offset": offset},
        ).fetchall()
        return [self._card(row) for row in rows]

    @staticmethod
    def _card(row: dict[str, Any]) -> DatasetCard:
        desc = str(row.get("description") or "")
        if len(desc) > 220:
            desc = desc[:217].rstrip() + "..."
        urls = [u for u in (row.get("file_urls") or []) if _safe_http_url(u)]
        return DatasetCard(
            uid=f"published:{row['catalog']}/{row['record_key']}",
            kind="published",
            id=f"{row['catalog']}/{row['record_key']}",
            title=str(row.get("title") or row["record_key"]),
            summary=desc,
            status="published",
            status_label="published (not linked yet)",
            source_group=str(row["catalog"]),
            publisher=str(row.get("publisher") or row["catalog"]),
            modified=str(row.get("modified") or ""),
            years=str(row.get("years") or ""),
            formats=list(row.get("formats") or []),
            join_keys=list(row.get("join_keys") or []),
            url=_safe_http_url(row.get("page_url")) or (urls[0] if urls else None),
        )

    def get_detail(
        self,
        conn: ReadOnlyConnection | None,
        dataset_id: str,
        *,
        root: Path = ROOT,
    ) -> dict[str, Any] | None:
        if conn is None or "/" not in dataset_id:
            return None
        catalog, record_key = dataset_id.split("/", 1)
        try:
            row = conn.execute(
                """
                SELECT catalog, record_key, title, publisher, description, keywords,
                       modified, years, licence, access, page_url, file_urls,
                       formats, join_keys, record
                FROM catalog.published_dataset
                WHERE catalog = %s AND record_key = %s AND removed_at IS NULL
                """,
                (catalog, record_key),
            ).fetchone()
        except psycopg.errors.UndefinedTable:
            if isinstance(conn, psycopg.Connection):
                conn.rollback()
            return None
        if not row:
            return None
        file_urls = [u for u in (row.get("file_urls") or []) if _safe_http_url(u)]
        return {
            "uid": f"published:{catalog}/{record_key}",
            "kind": "published",
            "id": dataset_id,
            "title": str(row.get("title") or record_key),
            "summary": str(row.get("description") or ""),
            "status": "published",
            "status_label": "published (not linked yet)",
            "source_group": catalog,
            "publisher": str(row.get("publisher") or catalog),
            "modified": str(row.get("modified") or ""),
            "years": str(row.get("years") or ""),
            "licence": str(row.get("licence") or ""),
            "access": str(row.get("access") or ""),
            "formats": list(row.get("formats") or []),
            "join_keys": list(row.get("join_keys") or []),
            "keywords": str(row.get("keywords") or ""),
            "tables": [],
            "previewable_tables": [],
            "fields": [],
            "guides": [],
            "load_state": None,
            "url": _safe_http_url(row.get("page_url")) or (file_urls[0] if file_urls else None),
            "file_urls": file_urls,
            "raw_metadata": _json_safe(row.get("record")),
        }


def _default_adapters() -> tuple[DatasetAdapter | PagedDatasetAdapter, ...]:
    from .catalog_adapters import ProviderCatalogAdapter

    return (
        InternalDatasetAdapter(),
        ProviderCatalogAdapter(),
        PublishedDatasetAdapter(),
    )


DEFAULT_ADAPTERS: tuple[DatasetAdapter | PagedDatasetAdapter, ...] = _default_adapters()


def browse_datasets(
    conn: ReadOnlyConnection | None,
    *,
    q: str = "",
    kind: str = "",
    status: str = "",
    catalog: str = "",
    join_key: str = "",
    limit: int = 30,
    offset: int = 0,
    root: Path = ROOT,
    adapters: tuple[DatasetAdapter | PagedDatasetAdapter, ...] = DEFAULT_ADAPTERS,
) -> dict[str, Any]:
    """Return paginated normalized dataset cards and facet counts across adapters."""
    cards: list[DatasetCard] = []
    large: list[tuple[PagedDatasetAdapter, CardSummary]] = []
    warnings: list[str] = []
    for adapter in adapters:
        if kind and adapter.kind != kind:
            continue
        if isinstance(adapter, PagedDatasetAdapter):
            summary = adapter.summarize(conn, q=q, status=status, catalog=catalog, join_key=join_key)
            large.append((adapter, summary))
            warnings.extend(summary.warnings)
            continue
        found, adapter_warnings = adapter.list_cards(conn, q=q, status=status, catalog=catalog, join_key=join_key, root=root)
        cards.extend(found)
        warnings.extend(adapter_warnings)

    cards.sort(key=lambda c: (_STATUS_ORDER.get(c.status, 99), c.kind != "internal", c.title.lower(), c.id))
    kind_counts = Counter(c.kind for c in cards)
    status_counts = Counter(c.status for c in cards)
    catalog_counts = Counter(c.source_group for c in cards)
    join_key_counts = Counter(k for c in cards for k in c.join_keys)
    for adapter, summary in large:
        if summary.total:
            kind_counts[adapter.kind] += summary.total
        status_counts.update(summary.statuses)
        catalog_counts.update(summary.catalogs)
        join_key_counts.update(summary.join_keys)

    # Three runs, one after the other: our own and provider cards up to "published", then the
    # entries held in the database, then candidates and exclusions. Each is sliced on its own.
    published_rank = _STATUS_ORDER["published"]
    before = [c for c in cards if _STATUS_ORDER.get(c.status, 99) <= published_rank]
    after = [c for c in cards if _STATUS_ORDER.get(c.status, 99) > published_rank]
    page = before[offset : offset + limit]
    start = len(before)
    for adapter, summary in large:
        skip, room = max(0, offset - start), limit - len(page)
        if room > 0 and skip < summary.total:
            page.extend(adapter.page(conn, q=q, catalog=catalog, join_key=join_key, limit=room, offset=skip))
        start += summary.total
    skip, room = max(0, offset - start), limit - len(page)
    if room > 0:
        page.extend(after[skip : skip + room])
    total = start + len(after)
    return {
        "query": q,
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [asdict(c) for c in page],
        "facets": {
            "kinds": dict(sorted(kind_counts.items())),
            "statuses": dict(sorted(status_counts.items(), key=lambda pair: (_STATUS_ORDER.get(pair[0], 99), pair[0]))),
            "catalogs": dict(sorted(catalog_counts.items(), key=lambda pair: (-pair[1], pair[0]))),
            "join_keys": dict(sorted(join_key_counts.items(), key=lambda pair: (-pair[1], pair[0]))),
        },
        "warnings": warnings,
    }


def get_dataset_detail(
    conn: ReadOnlyConnection | None,
    kind: str,
    dataset_id: str,
    *,
    root: Path = ROOT,
    adapters: tuple[DatasetAdapter | PagedDatasetAdapter, ...] = DEFAULT_ADAPTERS,
) -> dict[str, Any] | None:
    """Look up full normalized detail for one dataset by adapter ``kind`` and ``id``."""
    adapter = next((a for a in adapters if a.kind == kind), None)
    if adapter is None:
        raise ValueError(f"Unknown dataset kind: {kind!r}")
    return adapter.get_detail(conn, dataset_id, root=root)


def preview_table(
    conn: ReadOnlyConnection,
    schema: str,
    table: str,
    *,
    limit: int = 25,
) -> dict[str, Any]:
    """Return a bounded read-only sample of an allowlisted PostgreSQL table or view.

    Raises ``ValueError`` for disallowed schemas or invalid identifiers and
    ``LookupError`` when the relation does not exist in ``pg_catalog``.
    """
    if schema not in ALLOWED_PREVIEW_SCHEMAS:
        raise ValueError(f"Schema {schema!r} is not allowlisted for browser preview.")
    if not _IDENT.match(table):
        raise ValueError(f"Invalid table identifier: {table!r}")
    capped_limit = max(1, min(limit, 100))

    meta = conn.execute(
        """
        SELECT c.oid, c.relkind, c.reltuples::bigint AS row_estimate
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
        """,
        (schema, table),
    ).fetchone()
    if not meta:
        raise LookupError(f"Table or view {schema}.{table} does not exist.")

    col_rows = conn.execute(
        """
        SELECT a.attname AS name, pg_catalog.format_type(a.atttypid, a.atttypmod) AS type
        FROM pg_catalog.pg_attribute a
        WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped
        ORDER BY a.attnum
        """,
        (meta["oid"],),
    ).fetchall()
    columns = [{"name": str(c["name"]), "type": str(c["type"])} for c in col_rows]
    col_names = [c["name"] for c in columns]

    query = sql.SQL("SELECT {} FROM {}.{} LIMIT %s").format(
        sql.SQL(", ").join(sql.Identifier(name) for name in col_names),
        sql.Identifier(schema),
        sql.Identifier(table),
    )
    rows = conn.execute(query, (capped_limit,)).fetchall()
    return {
        "schema": schema,
        "table": table,
        "row_estimate": int(meta["row_estimate"]) if meta["row_estimate"] is not None and meta["row_estimate"] >= 0 else None,
        "limit": capped_limit,
        "columns": columns,
        "rows": [[_json_safe(r.get(name)) for name in col_names] for r in rows],
    }
