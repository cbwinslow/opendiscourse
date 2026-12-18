"""Safe, named research exports from canonical database relations."""

from __future__ import annotations

import csv
import json
import os
import tempfile
from collections.abc import Callable, Iterable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

from .db import connect
from .feedback import spinner

_FORMATS = ("csv", "jsonl", "parquet")

_MEASUREMENT_FIELDS = (
    "measurement_id",
    "dataset_id",
    "field_id",
    "geography_id",
    "period_start",
    "period_end",
    "vintage_date",
    "value_numeric",
    "value_text",
    "unit",
    "margin_of_error",
    "flags",
    "source_payload_id",
)

EXPORTS = {
    "measurements": (
        _MEASUREMENT_FIELDS,
        "SELECT " + ", ".join(_MEASUREMENT_FIELDS) + " FROM fact.measurement "
        "ORDER BY dataset_id, field_id, period_start, measurement_id",
    ),
}


# Read-only exports over the evidence marts (Phase 8D). Every column, filter and
# ordering is reviewed here; callers pass values only, never SQL. Large relations
# require a filter (or an explicit row limit) so an export can never pull tens of
# millions of rows into memory. ``identifier`` filters resolve through the official
# identifier tables (never a display name).
MAX_EXPORT_ROWS = 1_000_000
DEFAULT_MART_LIMIT = 100_000


class MartExport:
    """One reviewed mart export: columns, allowed filters, and whether a filter is required."""

    def __init__(
        self,
        relation: str,
        fields: tuple[str, ...],
        order_by: str,
        filters: tuple[str, ...] = (),
        identifier: tuple[str, str, frozenset[str]] | None = None,
        requires_filter: bool = False,
    ) -> None:
        self.relation = relation
        self.fields = fields
        self.order_by = order_by
        self.filters = filters
        # (entity column, identifier table, allowed namespaces)
        self.identifier = identifier
        self.requires_filter = requires_filter


_EVIDENCE_TAIL = (
    "domain",
    "source_record_id",
    "occurred_at",
    "title",
    "role",
    "amount",
    "canonical_url",
    "source_artifact_id",
    "reliability_tier",
    "metric_version",
)
_PERSON_NAMESPACES = frozenset({"bioguide", "fec"})
_ORG_NAMESPACES = frozenset({"ein", "uei", "senate_lda_registrant", "senate_lda_client"})

MART_EXPORTS: dict[str, MartExport] = {
    "person_evidence": MartExport(
        "mart.mart_person_evidence",
        ("person_id", *_EVIDENCE_TAIL),
        "person_id, occurred_at, domain, source_record_id",
        filters=("domain",),
        identifier=("person_id", "core.person_identifier", _PERSON_NAMESPACES),
        requires_filter=True,
    ),
    "organization_evidence": MartExport(
        "mart.mart_organization_evidence",
        ("organization_id", *_EVIDENCE_TAIL),
        "organization_id, occurred_at, domain, source_record_id",
        filters=("domain",),
        identifier=("organization_id", "core.organization_identifier", _ORG_NAMESPACES),
    ),
    "hearing_roster": MartExport(
        "mart.mart_hearing_roster",
        (
            "document_id", "package_id", "hearing_title", "congress", "chamber", "hearing_date",
            "committee_authority_id", "committee_name", "bioguide_id", "roster_role", "party",
            "state", "person_id", "person_join_status", "canonical_url", "source_artifact_id",
            "reliability_tier", "metric_version",
        ),
        "hearing_date, package_id, bioguide_id",
        filters=("congress", "package_id", "bioguide_id"),
    ),
    "floor_speeches": MartExport(
        "mart.mart_floor_speeches",
        (
            "document_id", "granule_id", "issue_id", "title", "published_at", "granule_class",
            "chamber", "citation", "page_start", "page_end", "bioguide_id", "speaker_role",
            "party", "state", "person_id", "person_join_status", "canonical_url", "html_url",
            "pdf_url", "source_artifact_id", "reliability_tier", "metric_version",
        ),
        "published_at, granule_id, bioguide_id",
        filters=("issue_id", "bioguide_id"),
    ),
    "record_bill_references": MartExport(
        "mart.mart_record_bill_references",
        (
            "document_id", "granule_id", "issue_id", "title", "published_at", "congress",
            "bill_type", "bill_number", "reference_context", "bill_id", "bill_link_status",
            "canonical_url", "source_artifact_id", "reliability_tier", "metric_version",
        ),
        "published_at, granule_id, bill_type, bill_number",
        filters=("issue_id", "congress", "bill_type", "bill_number"),
    ),
    "bill_clauses": MartExport(
        "mart.mart_bill_clauses",
        (
            "chunk_id", "document_id", "ordinal", "congress", "bill_type", "bill_number",
            "version_code", "bill_stage", "section_number", "heading", "structural_path",
            "xml_id", "token_count", "clause_text", "canonical_url", "source_artifact_id",
            "reliability_tier", "metric_version",
        ),
        "congress, bill_type, bill_number, version_code, ordinal",
        filters=("congress", "bill_type", "bill_number", "version_code"),
        requires_filter=True,
    ),
}


def available_exports() -> tuple[str, ...]:
    """Return the stable names accepted by the researcher export API."""
    return (*EXPORTS, *MART_EXPORTS)


def _mart_statement(
    spec: MartExport, filters: dict[str, str], identifier: str | None, limit: int | None
) -> tuple[str, list[Any], int]:
    """Build a bound-parameter SELECT for a reviewed mart export (values only from callers)."""
    unknown = sorted(set(filters) - set(spec.filters))
    if unknown:
        raise ValueError(
            f"Unsupported filter(s) {unknown} for {spec.relation}; allowed: {list(spec.filters)}"
        )
    where: list[str] = []
    params: list[Any] = []
    for column, value in filters.items():
        where.append(f"{column}::text = %s")
        params.append(str(value))
    if identifier is not None:
        if spec.identifier is None:
            raise ValueError(f"{spec.relation} does not support an identifier filter")
        entity_col, table, namespaces = spec.identifier
        namespace, sep, external = identifier.partition(":")
        if not sep or not external.strip() or namespace not in namespaces:
            raise ValueError(
                f"identifier must be namespace:value with namespace in {sorted(namespaces)}; "
                "names are never accepted"
            )
        where.append(
            f"{entity_col} IN (SELECT {entity_col} FROM {table} "
            "WHERE namespace = %s AND external_id = %s)"
        )
        params += [namespace, external.strip()]
    if spec.requires_filter and not where and limit is None:
        raise ValueError(
            f"{spec.relation} is large: pass a filter ({', '.join(spec.filters) or 'identifier'}) "
            "or an explicit --limit"
        )
    if limit is not None and not 1 <= limit <= MAX_EXPORT_ROWS:
        raise ValueError(f"limit must be between 1 and {MAX_EXPORT_ROWS}")
    cap = limit if limit is not None else DEFAULT_MART_LIMIT
    sql = f"SELECT {', '.join(spec.fields)} FROM {spec.relation}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {spec.order_by} LIMIT %s"
    params.append(cap + 1)  # fetch one extra row so truncation is detectable, never silent
    return sql, params, cap


def export_relation(
    name: str,
    output: Path,
    format_: str,
    *,
    filters: dict[str, str] | None = None,
    identifier: str | None = None,
    limit: int | None = None,
) -> int:
    """Export one approved relation without accepting arbitrary SQL input.

    Mart exports accept only reviewed filters, an official ``namespace:value``
    identifier, and a row limit. A result larger than the limit raises instead of
    being silently cut short.
    """
    if format_ not in _FORMATS:
        raise ValueError(f"format must be one of: {', '.join(_FORMATS)}")
    params: list[Any] | None = None
    cap: int | None = None
    if name in MART_EXPORTS:
        spec = MART_EXPORTS[name]
        fields = spec.fields
        statement, params, cap = _mart_statement(spec, filters or {}, identifier, limit)
    elif name in EXPORTS:
        if filters or identifier or limit is not None:
            raise ValueError(f"{name} does not take filters or a limit")
        fields, statement = EXPORTS[name]
    else:
        raise ValueError(
            f"Unknown export {name!r}; choose one of: {', '.join(available_exports())}"
        )
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing export: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with spinner(f"Exporting {name} as {format_}") as update:
        try:
            with connect() as connection, connection.cursor() as cursor:
                cursor.execute(statement, params)
                rows = cursor.fetchall()
        except psycopg.Error as exc:
            raise RuntimeError(f"Export query failed: {exc}") from exc
        if cap is not None and len(rows) > cap:
            raise ValueError(
                f"{name} has more than {cap} matching rows; narrow the filter or raise --limit "
                f"(maximum {MAX_EXPORT_ROWS})"
            )
        update(f"Writing {len(rows)} {name} rows")
        _write(rows, output, format_, fields)
    return len(rows)


def _json_scalar(key: str, value: Any) -> str:
    """Render one field as a JSON token, keeping Decimal precision exact.

    Routing Decimal through ``float`` would round it; formatting it as fixed-point
    text and splicing that text in directly preserves the database's exact scale
    (``0.10`` stays ``0.10``) without pulling in a JSON library that special-cases
    ``Decimal``.
    """
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Cannot export non-finite value for {key!r}: {value}")
        return format(value, "f")
    return json.dumps(value, default=str)


def _dumps_row(row: dict[str, Any]) -> str:
    """Serialize one row as a compact JSON object with exact Decimal precision."""
    fields = (f"{json.dumps(key)}: {_json_scalar(key, value)}" for key, value in sorted(row.items()))
    return "{" + ", ".join(fields) + "}"


def _atomic_write(
    output: Path, mode: str, writer: Callable[[Any], None], **open_kwargs: Any
) -> None:
    """Write through a same-directory temp file, then publish with an exclusive, atomic link.

    ``os.link`` fails with ``FileExistsError`` if ``output`` already exists, so two
    concurrent exports can never both succeed and a partially written file is never
    visible at the final path.
    """
    fd, tmp_name = tempfile.mkstemp(dir=output.parent, prefix=f".{output.name}.")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, mode, **open_kwargs) as stream:
            writer(stream)
        os.link(tmp_path, output)
    except FileExistsError:
        raise FileExistsError(f"Refusing to overwrite existing export: {output}") from None
    finally:
        tmp_path.unlink(missing_ok=True)


def _write(
    rows: Iterable[dict[str, Any]],
    output: Path,
    format_: str,
    fields: Sequence[str] = (),
) -> None:
    """Write rows in a portable researcher format, publishing atomically."""
    if format_ not in _FORMATS:
        raise ValueError(f"format must be one of: {', '.join(_FORMATS)}")
    materialized = list(rows)
    fieldnames = list(fields) if fields else (list(materialized[0]) if materialized else [])
    if format_ == "csv":

        def write_csv(stream: Any) -> None:
            writer = csv.DictWriter(stream, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(materialized)

        _atomic_write(output, "w", write_csv, newline="")
        return
    if format_ == "jsonl":

        def write_jsonl(stream: Any) -> None:
            for row in materialized:
                stream.write(_dumps_row(row) + "\n")

        _atomic_write(output, "w", write_jsonl)
        return

    try:
        import polars as pl
    except ImportError as exc:
        raise RuntimeError("Parquet export requires `uv sync --extra analytics`") from exc

    def write_parquet(stream: Any) -> None:
        pl.DataFrame(materialized).write_parquet(stream)

    _atomic_write(output, "wb", write_parquet)
