"""Read-only FastAPI backend for the OpenDiscourse Investigative Explorer.

Serves allowlisted read-only JSON endpoints over PostgreSQL (enforced with
``default_transaction_read_only=on``), optional provider-neutral AI research
briefs, and pre-compiled static frontend assets from ``web/static/`` so
citizens need zero Node.js setup to run the site locally.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx
import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..find_dataset import find_datasets
from ..repositories.published_datasets import search_published
from . import brief, census, datasets, ops, progress, queries, reader, series, studies

STATIC_DIR = Path(__file__).resolve().parent / "static"

ConnFactory = Callable[[], AbstractContextManager[queries.ReadOnlyConnection]]


class TokenizeRequest(BaseModel):
    """Request body for ``POST /api/reader/tokenize``."""

    text: str = Field(..., max_length=25000)
    congress: int | None = Field(default=None, ge=1)


class BriefRequest(BaseModel):
    """Request body for ``POST /api/brief``."""

    kind: Literal["person", "organization", "bill", "state_bill", "search"]
    namespace: str | None = None
    external_id: str | None = None
    congress: int | None = Field(default=None, ge=1)
    jurisdiction: str | None = None
    session: str | None = None
    bill_type: str | None = None
    bill_number: str | None = None
    query: str | None = None
    question: str | None = None


def _timeline_to_csv(rows: list[dict[str, Any]]) -> str:
    """Serialize dossier timeline rows as RFC-4180 CSV."""
    fieldnames = [
        "domain",
        "occurred_at",
        "title",
        "role",
        "amount",
        "canonical_url",
        "reliability_tier",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def create_app(
    *,
    conn_factory: ConnFactory | None = None,
    static_dir: Path | None = None,
    ai_config: brief.AIConfig | None = None,
    http_client: httpx.Client | None = None,
) -> FastAPI:
    """Build the read-only Investigative Explorer FastAPI application."""
    open_conn: ConnFactory = conn_factory or queries.connect_readonly
    assets_dir = static_dir or STATIC_DIR

    app = FastAPI(
        title="OpenDiscourse Investigative Explorer API",
        description=(
            "Read-only, provenance-first API over the OpenDiscourse U.S. public-policy "
            "warehouse. All dossiers resolve strictly by official identifier."
        ),
        version="0.1.0",
    )

    @app.exception_handler(psycopg.errors.QueryCanceled)
    def handle_query_timeout(_request: Request, _exc: psycopg.errors.QueryCanceled) -> JSONResponse:
        return JSONResponse(
            status_code=504,
            content={
                "detail": (
                    "Query exceeded the 15-second read-only safety timeout while the database "
                    "was busy. Please narrow your filter or retry."
                )
            },
        )

    @app.exception_handler(psycopg.errors.UndefinedTable)
    def handle_unbuilt_view(_request: Request, exc: psycopg.errors.UndefinedTable) -> JSONResponse:
        name = exc.diag.message_primary or "A table is missing"
        return JSONResponse(status_code=503, content={"detail": f"{name}. Build the report views with `research-db build-marts`, then retry."})

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "read_only": True}

    @app.get("/api/stats")
    def stats() -> dict[str, Any]:
        with open_conn() as conn:
            return queries.get_warehouse_stats(conn)

    @app.get("/api/progress")
    def loading_progress() -> dict[str, Any]:
        with open_conn() as conn:
            return progress.get_progress(conn)

    @app.get("/api/search")
    def search(
        q: str = Query(..., min_length=1, max_length=200),
        type: str = Query("all", alias="type"),
        limit: int = Query(25, ge=1, le=100),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return queries.search_entities(conn, q, entity_type=type, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/person/{namespace}/{external_id:path}/export")
    def person_export(
        namespace: str,
        external_id: str,
        format: Literal["json", "csv"] = Query("json"),
        limit: int = Query(200, ge=1, le=250),
    ) -> Response:
        with open_conn() as conn:
            result = queries.get_person_dossier(conn, namespace, external_id, limit=limit)
        if result["status"] == "unresolved":
            raise HTTPException(
                status_code=404,
                detail=f"No person found for {namespace}:{external_id}",
            )
        safe_id = f"{namespace}-{external_id}".replace("/", "_")
        if format == "csv":
            csv_body = _timeline_to_csv(result.get("timeline", []))
            return Response(
                content=csv_body,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="person-{safe_id}.csv"'},
            )
        return Response(
            content=json.dumps(result, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="person-{safe_id}.json"'},
        )

    @app.get("/api/person/{namespace}/{external_id:path}/individual-donors")
    def person_individual_donors(
        namespace: str,
        external_id: str,
        limit: int = Query(25, ge=1, le=100),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                result = queries.get_person_individual_donors(
                    conn, namespace, external_id, limit=limit
                )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if result["status"] == "unresolved":
            raise HTTPException(
                status_code=404,
                detail=f"No person found for {namespace}:{external_id}",
            )
        return result

    @app.get("/api/person/{namespace}/{external_id:path}")
    def person_dossier(
        namespace: str,
        external_id: str,
        limit: int = Query(100, ge=1, le=250),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                result = queries.get_person_dossier(conn, namespace, external_id, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if result["status"] == "unresolved":
            raise HTTPException(
                status_code=404,
                detail=f"No person found for {namespace}:{external_id}",
            )
        return result

    @app.get("/api/organization/{namespace}/{external_id:path}/export")
    def organization_export(
        namespace: str,
        external_id: str,
        format: Literal["json", "csv"] = Query("json"),
        limit: int = Query(200, ge=1, le=250),
    ) -> Response:
        with open_conn() as conn:
            result = queries.get_organization_dossier(conn, namespace, external_id, limit=limit)
        if result["status"] == "unresolved":
            raise HTTPException(
                status_code=404,
                detail=f"No organization found for {namespace}:{external_id}",
            )
        safe_id = f"{namespace}-{external_id}".replace("/", "_")
        if format == "csv":
            csv_body = _timeline_to_csv(result.get("timeline", []))
            return Response(
                content=csv_body,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="org-{safe_id}.csv"'},
            )
        return Response(
            content=json.dumps(result, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="org-{safe_id}.json"'},
        )

    @app.get("/api/organization/{namespace}/{external_id:path}")
    def organization_dossier(
        namespace: str,
        external_id: str,
        limit: int = Query(100, ge=1, le=250),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                result = queries.get_organization_dossier(conn, namespace, external_id, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if result["status"] == "unresolved":
            raise HTTPException(
                status_code=404,
                detail=f"No organization found for {namespace}:{external_id}",
            )
        return result

    @app.get("/api/bills/{congress}/{bill_type}/{bill_number}")
    def bill_dossier(
        congress: int,
        bill_type: str,
        bill_number: str,
        limit: int = Query(100, ge=1, le=250),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                result = queries.get_bill_dossier(
                    conn, congress, bill_type, bill_number, limit=limit
                )
                reason = queries.why_bill_is_absent(conn, congress, bill_type) if result["status"] == "unresolved" else ""
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if result["status"] == "unresolved":
            raise HTTPException(
                status_code=404,
                detail=f"No federal bill found for {congress} {bill_type} {bill_number}.{reason}",
            )
        result["studies"] = studies.studies_of_bill(congress, bill_type, bill_number)
        return result

    @app.get("/api/bill-timeline/{bill_id}")
    def bill_timeline(bill_id: str, kind: Annotated[list[str] | None, Query()] = None, limit: int = Query(10000, ge=1, le=10000)) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return queries.get_bill_timeline(conn, bill_id, kinds=kind, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/senate-amendment/{congress}/{number}/words")
    def amendment_words(congress: int, number: str, limit: int = Query(20000, ge=1, le=200000)) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return queries.get_amendment_words(conn, congress, number, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/law/{law_number}")
    def law_effects(law_number: str, limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return queries.get_law_effects(conn, law_number, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/report-card/{bioguide}")
    def member_report_card(bioguide: str, congress: int | None = Query(None, ge=1, le=200)) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return queries.get_member_report_card(conn, bioguide, congress=congress)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/state-bills/{jurisdiction}/{session}/{bill_type}/{bill_number}")
    def state_bill_dossier(
        jurisdiction: str,
        session: str,
        bill_type: str,
        bill_number: str,
        limit: int = Query(100, ge=1, le=250),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                result = queries.get_state_bill_dossier(
                    conn, jurisdiction, session, bill_type, bill_number, limit=limit
                )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if result["status"] == "unresolved":
            raise HTTPException(
                status_code=404,
                detail=f"No state bill found for {jurisdiction} {session} {bill_type} {bill_number}",
            )
        return result

    @app.get("/api/clauses/search")
    def clauses_search(
        q: str = Query(..., min_length=1, max_length=200),
        congress: int | None = Query(default=None, ge=1),
        limit: int = Query(25, ge=1, le=100),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return queries.search_bill_clauses(conn, q, congress=congress, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/datasets/search")
    def datasets_search(q: str = Query(..., min_length=1, max_length=200), limit: int = Query(25, ge=1, le=100)) -> dict[str, Any]:
        """Datasets on a subject: what we hold, then what federal agencies publish."""
        try:
            with open_conn() as conn:
                published = search_published(conn, [q], limit=limit)
            ours = find_datasets([q], limit=5)
        except FileNotFoundError:  # an installed package has no inventory/ folder: say so, and still show the agencies' lists
            return {"query": q, "held": None, **published}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        except psycopg.errors.UndefinedTable:
            raise HTTPException(status_code=503, detail="The agencies' dataset lists are not in this database yet. Upgrade it, then run `research-db load-dataset-lists`.") from None
        every_word = ours["words_matched"] == len(ours["words"])
        return {"query": q, "held": [{k: d[k] for k in ("id", "title", "state", "state_means", "tables")} for d in ours["datasets"]] if every_word else [], **published}

    @app.get("/api/datasets/browse")
    def datasets_browse(
        q: str = Query("", max_length=200),
        kind: str = Query("", max_length=40),
        status: str = Query("", max_length=40),
        catalog: str = Query("", max_length=80),
        join_key: str = Query("", max_length=60),
        limit: int = Query(30, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ) -> dict[str, Any]:
        """Browse internal and published datasets through one polymorphic contract."""
        with open_conn() as conn:
            return datasets.browse_datasets(
                conn,
                q=q,
                kind=kind,
                status=status,
                catalog=catalog,
                join_key=join_key,
                limit=limit,
                offset=offset,
            )

    @app.get("/api/datasets/detail/{kind}/{dataset_id:path}")
    def datasets_detail(kind: str, dataset_id: str) -> dict[str, Any]:
        """Return full metadata and field/check details for one dataset."""
        try:
            with open_conn() as conn:
                detail = datasets.get_dataset_detail(conn, kind, dataset_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Dataset {kind}:{dataset_id} was not found")
        return detail

    @app.get("/api/datasets/preview/{schema}/{table}")
    def datasets_preview(
        schema: str,
        table: str,
        limit: int = Query(25, ge=1, le=100),
    ) -> dict[str, Any]:
        """Return a bounded read-only sample of an allowlisted warehouse table or view."""
        try:
            with open_conn() as conn:
                return datasets.preview_table(conn, schema, table, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        except psycopg.errors.InsufficientPrivilege as exc:
            raise HTTPException(status_code=403, detail=f"Preview denied: {exc}") from None

    @app.post("/api/reader/tokenize")
    def reader_tokenize(payload: TokenizeRequest) -> dict[str, Any]:
        """Tokenize legal prose into plain text and clickable citation spans."""
        return {
            "congress": payload.congress,
            "tokens": reader.tokenize_legal_text(payload.text, congress=payload.congress),
        }

    @app.get("/api/ops/overview")
    def ops_overview(
        limit: int = Query(40, ge=1, le=200),
        errors_only: bool = Query(False),
    ) -> dict[str, Any]:
        """Return read-only telemetry summary, command runs, slow spans, and failing checks."""
        with open_conn() as conn:
            return ops.get_ops_overview(conn, limit=limit, errors_only=errors_only)

    @app.get("/api/ops/commands/{command_id}/spans")
    def ops_command_spans(command_id: str) -> dict[str, Any]:
        """Return the span waterfall for one recorded command run."""
        try:
            with open_conn() as conn:
                return ops.get_command_spans(conn, command_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None

    @app.get("/api/series/search")
    def series_search(
        q: str = Query(..., min_length=1, max_length=200),
        source: str | None = Query(default=None),
        limit: int = Query(25, ge=1, le=100),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return series.find_series(conn, q, source=source, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/series/{series_id}")
    def series_values(
        series_id: str,
        start: date | None = None,
        end: date | None = None,
        limit: int = Query(1_000, ge=1, le=series.MAX_VALUES),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                result = series.get_series(conn, series_id, start=start, end=end, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if result is None:
            raise HTTPException(status_code=404, detail=f"No series {series_id}")
        return result

    @app.get("/api/census/figures")
    def census_figures(q: str = Query(..., min_length=1, max_length=200), limit: int = Query(25, ge=1, le=200)) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return census.find_figures(conn, q, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/census/places")
    def census_places(
        q: str = Query(..., min_length=1, max_length=200),
        level: str | None = Query(default=None),
        limit: int = Query(25, ge=1, le=200),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                return census.find_places(conn, q, level=level, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/census/{figure}/place/{geo_id}")
    def census_place_history(figure: str, geo_id: str) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                result = census.get_place_history(conn, figure, geo_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if result is None:
            raise HTTPException(status_code=404, detail=f"No figure {figure} or no place {geo_id}")
        return result

    @app.get("/api/census/{figure}/level/{level}")
    def census_figure_by_place(
        figure: str,
        level: str,
        year: int | None = None,
        window: int = 5,
        state: str | None = None,
        lowest_first: bool = False,
        limit: int = Query(100, ge=1, le=census.MAX_PLACES),
    ) -> dict[str, Any]:
        try:
            with open_conn() as conn:
                result = census.get_figure_by_place(conn, figure, level, year=year, window=window, state=state, lowest_first=lowest_first, limit=limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if result is None:
            raise HTTPException(status_code=404, detail=f"No {window}-year release with {figure}")
        return result

    @app.get("/api/brief/status")
    def brief_status() -> dict[str, Any]:
        return brief.ai_status(ai_config)

    @app.post("/api/brief")
    def create_brief(payload: BriefRequest) -> dict[str, Any]:
        with open_conn() as conn:
            if payload.kind == "person":
                if not payload.namespace or not payload.external_id:
                    raise HTTPException(status_code=400, detail="namespace and external_id required")
                evidence = queries.get_person_dossier(
                    conn, payload.namespace, payload.external_id, limit=50
                )
            elif payload.kind == "organization":
                if not payload.namespace or not payload.external_id:
                    raise HTTPException(status_code=400, detail="namespace and external_id required")
                evidence = queries.get_organization_dossier(
                    conn, payload.namespace, payload.external_id, limit=50
                )
            elif payload.kind == "bill":
                if not payload.congress or not payload.bill_type or not payload.bill_number:
                    raise HTTPException(
                        status_code=400, detail="congress, bill_type, and bill_number required"
                    )
                evidence = queries.get_bill_dossier(
                    conn, payload.congress, payload.bill_type, payload.bill_number, limit=50
                )
            elif payload.kind == "state_bill":
                if (
                    not payload.jurisdiction
                    or not payload.session
                    or not payload.bill_type
                    or not payload.bill_number
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="jurisdiction, session, bill_type, and bill_number required",
                    )
                evidence = queries.get_state_bill_dossier(
                    conn,
                    payload.jurisdiction,
                    payload.session,
                    payload.bill_type,
                    payload.bill_number,
                    limit=50,
                )
            else:
                if not payload.query:
                    raise HTTPException(status_code=400, detail="query required for search brief")
                evidence = queries.search_entities(conn, payload.query, entity_type="all", limit=20)

        if evidence.get("status") == "unresolved":
            raise HTTPException(status_code=404, detail="Requested entity was not found in warehouse")

        try:
            return brief.generate_brief(
                payload.kind,
                evidence,
                question=payload.question,
                config=ai_config,
                http_client=http_client,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Configured AI endpoint returned an error: {exc}",
            ) from None

    # Mount pre-compiled frontend assets if present.
    assets_subdir = assets_dir / "assets"
    if assets_subdir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_subdir), name="assets")

    index_file = assets_dir / "index.html"

    @app.get("/", include_in_schema=False)
    def root() -> Response:
        if index_file.is_file():
            return FileResponse(index_file)
        return HTMLResponse(
            "<html><body style='background:#0b0f17;color:#e5e7eb;font-family:sans-serif;padding:2rem'>"
            "<h1>OpenDiscourse Investigative Explorer API</h1>"
            "<p>The read-only API is running. Explore <a style='color:#60a5fa' href='/docs'>/docs</a> "
            "or <a style='color:#60a5fa' href='/api/stats'>/api/stats</a>.</p>"
            "</body></html>"
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str) -> Response:
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        candidate = (assets_dir / full_path).resolve()
        if assets_dir.is_dir() and candidate.is_file() and str(candidate).startswith(str(assets_dir.resolve())):
            return FileResponse(candidate)
        if index_file.is_file():
            return FileResponse(index_file)
        return JSONResponse({"detail": "Not Found"}, status_code=404)

    return app


def run_server(host: str = "127.0.0.1", port: int = 8080) -> None:
    """Start the local read-only Investigative Explorer HTTP server with Uvicorn."""
    import uvicorn

    uvicorn.run(create_app(), host=host, port=port, log_level="info")
