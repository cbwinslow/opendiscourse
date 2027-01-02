from __future__ import annotations

import contextlib
import csv
import json
import shlex
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import psycopg
import typer
import yaml
from sqlalchemy.exc import SQLAlchemyError

from .audit import audit_leg
from .browser import (
    basket as catalog_basket,
)
from .browser import (
    draft as catalog_draft,
)
from .browser import (
    facets as catalog_facets,
)
from .browser import (
    launch as launch_browser,
)
from .browser import (
    search as catalog_search,
)
from .browser import (
    sync_acs,
)
from .capacity import GiB, remote_size, storage_preview
from .catalog import seed_federal_organizations, sync_inventory, validate_inventory
from .census_files_cli import (
    download_census,
    load_area_tables,
    load_decennial,
    load_housing_survey,
    load_survey_records,
    load_test_counties,
)
from .censushealth import census_health
from .congress_calendar import FIRST_LAW_DAYS, congresses_to_refresh, may_be_unpublished
from .congresshealth import congressional_health, recover_stale_congressional_runs
from .contracts import load_contracts, validate_contracts
from .corrections import apply_corrections
from .coverage import (
    FIRST_VOTES_CONGRESS,
    LAST_CONGRESS,
    coverage_report,
    format_table,
    normalize_congresses,
)
from .db import apply_migrations, connect
from .entity_profile import build_profile, parse_entity_ref
from .exports import available_exports, export_relation
from .feedback import (
    progress as render_progress,
)
from .feedback import (
    spinner as render_spinner,
)
from .feedback import (
    timed as render_timed,
)
from .govbackfill import backfill_billstatus_missing
from .govplan import plan_billstatus_backfill
from .identityexceptions import unresolved_congressional_identities
from .identitygate import status as person_join_status
from .ingestion.acs_bulk import preview_acs5_bulk_plan, write_acs5_bulk_plan
from .ingestion.bill_chunks import chunk_bills
from .ingestion.bill_text import BillTextConnector
from .ingestion.billstatus import BillStatusConnector
from .ingestion.bls import ingest_manifest as ingest_bls_manifest
from .ingestion.bls import ingest_series as ingest_bls_series
from .ingestion.bulk import (
    ArtifactSpec,
    advance_plan,
    approve_plan,
    download_plan,
    register_local,
)
from .ingestion.cbp_bulk import preview_cbp_bulk_plan, write_cbp_bulk_plan
from .ingestion.cbp_load import load_cbp, stage_cbp
from .ingestion.census import (
    STATE_FIPS,
    bootstrap_housing,
    describe_acs_table,
    discover_acs_tables,
    ingest_acs,
    load_acs_field_catalog,
    plan_contract,
    review_bulk_contract,
    search_acs_tables,
)
from .ingestion.census_crosswalk import (
    FAMILIES,
    load_crosswalk,
    preview_crosswalk_plan,
    stage_crosswalk,
    validate_crosswalk,
    write_crosswalk_plan,
)
from .ingestion.committee_membership import CommitteeMembershipConnector
from .ingestion.congress import ingest_bill
from .ingestion.connector import run_connector
from .ingestion.courtlistener import CourtListenerConnector
from .ingestion.dhc_bulk import preview_dhc_bulk_plan, write_dhc_bulk_plan
from .ingestion.dhc_load import load_dhc, stage_dhc
from .ingestion.division_boundary import link_division_boundaries
from .ingestion.executives import ExecutivesConnector
from .ingestion.fec_bulk import preview_family, register_family, stage_family
from .ingestion.fec_pas2 import FecPas2Connector
from .ingestion.fec_summary import FecSummaryConnector
from .ingestion.fred import ingest_manifest, ingest_series
from .ingestion.govinfo_hearings import GovInfoHearingsConnector
from .ingestion.govinfo_hearings import backfill_year as backfill_hearings_year
from .ingestion.govinfo_record import GovInfoRecordConnector
from .ingestion.house_fd import HouseFdConnector
from .ingestion.irs_990 import Irs990Connector
from .ingestion.legislators import LegislatorsConnector
from .ingestion.local_nyc_council import NycCouncilConnector
from .ingestion.openstates import download_monthly_dump, resolve_published_month
from .ingestion.openstates_promote import (
    backfill_openstates_auxiliary_tables,
    drop_older_openstates_months,
    promote_openstates_batch,
    promote_openstates_jurisdiction,
)
from .ingestion.openstates_restore import (
    SnapshotRejected,
    activate_snapshot,
    restore_snapshot,
)
from .ingestion.pep_bulk import preview_pep_bulk_plan, write_pep_bulk_plan
from .ingestion.pep_load import load_pep, stage_pep
from .ingestion.refresh_congress import run_refresh_congress
from .ingestion.refresh_openstates import run_refresh_openstates
from .ingestion.senate_lda import SenateLdaConnector
from .ingestion.senate_lda import backfill_year as backfill_lda_year
from .ingestion.tiger_bulk import preview_tiger_bulk_plan, write_tiger_bulk_plan
from .ingestion.tiger_load import load_tiger, stage_tiger
from .ingestion.tiger_validate import validate_tiger_plan
from .ingestion.treasury import ingest_yield_curve
from .ingestion.usaspending import UsaspendingConnector
from .ingestion.votes import VOTE_CONNECTORS
from .ingestion.voteview import VoteviewConnector
from .legload import load_billstatus
from .legreconcile import reconcile_billstatus
from .legvalidate import validate_billstatus
from .openstatesacquire import SnapshotCapacityError, SnapshotNotPublished
from .openstatesrefresh import dry_run_openstates_vote_refresh
from .openstatessnapshot import validate_snapshot_artifact, write_snapshot_manifest
from .openstatesstage import (
    publish_openstates_compatibility_views,
    validate_openstates_stage,
)
from .peopleload import (
    load_openstates_federal_organizations,
    load_openstates_federal_people,
    load_openstates_votes,
)
from .plans import due_plans, load_plans, run_plan
from .precedence import precedence_differs
from .progress import load_progress, validate_progress
from .providers.govinfo import BILL_TYPES
from .registry import status as registry_status
from .registry import sync as registry_sync
from .repositories.names import ENTITIES, UnrankedSource, resolve_names
from .repositories.people import merge_reviewed_people
from .repositories.runs import expire_stale_runs, loaded_coverage
from .repositories.source_status import source_status
from .repositories.votes import (
    classify_roll_calls,
    link_house_bills,
    link_senate_bills,
    prune_provider_votes,
)
from .runs_cli import runs_app
from .scaffold import ScaffoldError, new_provider
from .statistics_cli import load_statistics
from .votereconcile import reconcile_openstates_votes

app = typer.Typer(help="Research database setup and ingestion commands.")
ingest_app = typer.Typer(help="Provider ingestion commands.")
bootstrap_app = typer.Typer(help="Resumable bulk download and bootstrap commands.")
catalog_app = typer.Typer(
    help="Browse provider offerings, select resources, and create review-only drafts."
)
app.add_typer(ingest_app, name="ingest", hidden=True)
app.add_typer(bootstrap_app, name="bootstrap", hidden=True)
app.add_typer(runs_app, name="runs")
app.command("download-census")(download_census)
app.command("load-survey-records")(load_survey_records)
app.command("load-housing-survey")(load_housing_survey)
app.command("load-area-tables")(load_area_tables)
app.command("load-decennial")(load_decennial)
app.command("load-statistics")(load_statistics)
app.command("load-test-counties")(load_test_counties)
# Compatibility entry point for earlier scripts. The normal operator surface is
# intentionally just `browse`, `sync`, and `status`.
app.add_typer(catalog_app, name="catalog", hidden=True)


@app.command("export")
def export(
    relation: str = typer.Argument(..., help=f"Named relation: {', '.join(available_exports())}"),
    output: Path = typer.Option(..., "--output", "-o", help="New destination file."),
    format_: str = typer.Option("csv", "--format", help="csv, jsonl, or parquet."),
    identifier: str | None = typer.Option(
        None, "--id", help="Official identifier, e.g. bioguide:S000148 or ein:530196605."
    ),
    where: list[str] = typer.Option(
        [], "--where", help="Reviewed column filter as column=value; repeatable."
    ),
    limit: int | None = typer.Option(None, "--limit", min=1, help="Maximum rows to export."),
) -> None:
    """Export one approved research relation without accepting arbitrary SQL."""
    filters: dict[str, str] = {}
    for item in where:
        column, sep, value = item.partition("=")
        if not sep or not column.strip():
            raise typer.BadParameter(f"--where must look like column=value, got {item!r}")
        filters[column.strip()] = value
    try:
        count = export_relation(
            relation, output, format_, filters=filters, identifier=identifier, limit=limit
        )
    except (FileExistsError, RuntimeError, ValueError) as exc:
        typer.secho(f"Failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(f"Exported {count} {relation} rows to {output}.")


@app.command("init-db")
def init_db() -> None:
    """Create schemas, extensions, and tables, then seed the dataset catalog."""
    errors = validate_inventory() + validate_progress() + validate_contracts()
    if errors:
        raise typer.BadParameter("Invalid inventory: " + "; ".join(errors))
    apply_migrations()
    sync_inventory()
    seed_federal_organizations()
    typer.echo("Database initialized and source inventory synchronized.")


@app.command("new-provider")
def new_provider_command(
    name: str = typer.Argument(
        ..., help="New provider id in lowercase snake_case, e.g. fec_bulk."
    ),
) -> None:
    """Scaffold a new provider module, test stub, and sources.yaml entry."""
    repo_root = Path(__file__).resolve().parents[2]
    try:
        created = new_provider(name, repo_root)
    except ScaffoldError as exc:
        raise typer.BadParameter(str(exc)) from None
    for label, path in created.items():
        typer.echo(f"{label}: {path}")
    typer.echo("Next: fill in the TODOs, then read docs/adding-a-provider.md.")


@app.command("catalog-check", hidden=True)
def catalog_check() -> None:
    """Validate the version-controlled source inventory without connecting to Postgres."""
    errors = validate_inventory() + validate_progress() + validate_contracts()
    if errors:
        for error in errors:
            typer.echo(error)
        raise typer.Exit(1)
    typer.echo("Source inventory is valid.")


@app.command("progress-list", hidden=True)
def progress_list(
    state: str | None = typer.Option(None, help="Filter by progress state."),
) -> None:
    """List the tracked dataset and legacy-artifact work register."""
    for item in load_progress()["items"]:
        if state is None or item["state"] == state:
            typer.echo(
                f"{item['id']}\t{item['state']}\t{item.get('dataset') or '-'}\t{item['next']}"
            )


@app.command("progress-check", hidden=True)
def progress_check() -> None:
    """Validate the work register against the source catalog."""
    errors = validate_progress()
    if errors:
        for error in errors:
            typer.echo(error)
        raise typer.Exit(1)
    typer.echo("Progress register is valid.")


@app.command("contract-list", hidden=True)
def contract_list() -> None:
    """List short, version-controlled data selections."""
    for contract in load_contracts():
        typer.echo(
            f"{contract['id']}\t{contract['provider']}\t{contract['dataset']}\t{contract['target']}"
        )


@app.command("storage-preview", hidden=True)
def storage_preview_command(
    url: list[str] = typer.Option(
        ...,
        "--url",
        help="Remote artifact URL; repeat for every file in the planned batch.",
    ),
    stage_multiplier: float = typer.Option(
        1.0, min=0.0, help="Temporary stage size relative to downloads."
    ),
    database_multiplier: float = typer.Option(
        1.5, min=0.0, help="Postgres size relative to downloads."
    ),
    reserve_gib: int = typer.Option(
        100, min=1, help="Space that must remain free after the batch."
    ),
) -> None:
    """Preview conservative raw, staging, and database space before a download."""
    report = storage_preview(
        [remote_size(item) for item in url],
        stage_multiplier=stage_multiplier,
        database_multiplier=database_multiplier,
        reserve_bytes=reserve_gib * GiB,
    )
    typer.echo(json.dumps(report, indent=2, sort_keys=True))
    if not report["approved"]:
        raise typer.Exit(2)


@app.command("catalog-sync", hidden=True)
def catalog_sync(
    source: str = typer.Argument(..., help="Catalog adapter to sync; currently `acs`."),
    year: int = typer.Option(2024, min=2005),
) -> None:
    """Load a discovered provider catalog into reusable PostgreSQL resources."""
    if source != "acs":
        raise typer.BadParameter("Only `acs` is available today")
    typer.echo(f"Synchronized {sync_acs(year)} ACS resources.")


@app.command("catalog-search", hidden=True)
def catalog_search_command(
    text: str = typer.Option("", help="Search IDs, titles, and universes."),
    dataset: str = typer.Option("census.acs_5"),
    limit: int = typer.Option(50, min=1, max=500),
) -> None:
    """Search any synchronized provider catalog without contacting its provider."""
    typer.echo(
        json.dumps(
            catalog_search(dataset, text, limit), indent=2, sort_keys=True, default=str
        )
    )


@app.command("catalog-basket", hidden=True)
def catalog_basket_command(
    name: str = typer.Option("default", help="Persistent selection name."),
) -> None:
    """Show resources selected in a persistent catalog basket."""
    typer.echo(json.dumps(catalog_basket(name), indent=2, sort_keys=True, default=str))


@app.command("catalog-options", hidden=True)
def catalog_options(dataset: str = typer.Option("census.acs_5")) -> None:
    """Show discovered years and product types before opening the browser."""
    typer.echo(
        json.dumps(catalog_facets(dataset), indent=2, sort_keys=True, default=str)
    )


@app.command("catalog-draft", hidden=True)
def catalog_draft_command(name: str = typer.Option("default")) -> None:
    """Export a basket as a disabled, review-only contract draft."""
    typer.echo(catalog_draft(name))


@app.command("browse")
def browse(
    dataset: str | None = typer.Option(
        None, help="Start at one dataset, or omit to navigate providers."
    ),
    selection: str = typer.Option(
        "default", "--selection", "--basket", help="Persistent selection name."
    ),
    year: int | None = typer.Option(
        None, help="Filter to one discovered release year."
    ),
    product: str | None = typer.Option(
        None, help="Filter to one exact product type; normally choose it interactively."
    ),
    debug: bool = typer.Option(
        False,
        help="Write opt-in navigation diagnostics to lake metadata; search text is excluded.",
    ),
) -> None:
    """Open the keyboard catalog browser; Space selects and Enter inspects."""
    _catalog_ready()
    launch_browser(dataset, selection, year, product, debug)


def _catalog_ready(year: int = 2024) -> None:
    """Small metadata bootstrap for the normal interactive path."""
    apply_migrations()
    sync_inventory()
    registry_sync()


@app.command("sync")
def sync_command(
    refresh: bool = typer.Option(
        False,
        help="Re-read implemented provider metadata even when a local snapshot exists.",
    ),
    source: list[str] = typer.Option(
        [],
        "--source",
        help="Limit sync to an implemented source: acs, census, fred, or congress.",
    ),
    full: bool = typer.Option(
        False, help="Use a provider's explicit full-catalog mode; currently FRED only."
    ),
    preview: bool = typer.Option(
        False, help="Count a full catalog without storing resources; requires --full."
    ),
    index: bool = typer.Option(
        False,
        help="Run a bounded, resumable metadata-index batch; currently FRED only.",
    ),
    pages: int = typer.Option(
        1, min=1, max=20, help="FRED release-series pages to index when using --index."
    ),
    minutes: int | None = typer.Option(
        None,
        min=1,
        max=720,
        help="Run FRED indexing for this time budget instead of a page count.",
    ),
) -> None:
    """Refresh every implemented provider metadata catalog; never download bulk data."""
    apply_migrations()
    sync_inventory()
    if preview and not full:
        raise typer.BadParameter("--preview requires --full")
    if full and set(source) != {"fred"}:
        raise typer.BadParameter("full catalog mode requires exactly --source fred")
    if index and set(source) != {"fred"}:
        raise typer.BadParameter("metadata indexing requires exactly --source fred")
    if index and (full or preview):
        raise typer.BadParameter("use either --index or --full, not both")
    if minutes is not None and not index:
        raise typer.BadParameter("--minutes requires --index")
    if index and minutes is not None:
        with render_timed("Indexing FRED metadata", minutes * 60) as report:
            result = registry_sync(
                refresh, set(source), full, preview, None, minutes * 60, report
            )
    elif index:
        with render_progress("Preparing FRED metadata index", pages) as report:
            result = registry_sync(
                refresh, set(source), full, preview, pages, None, report
            )
    else:
        result = registry_sync(refresh, set(source) or None, full, preview)
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("status")
def status_command() -> None:
    """Show each provider/dataset and whether its browser adapter is ready."""
    apply_migrations()
    sync_inventory()
    typer.echo(json.dumps(registry_status(), indent=2, sort_keys=True, default=str))


@app.command("source-status")
def source_status_command(
    dataset: str = typer.Argument(..., help="Dataset identifier from a reviewed source contract."),
) -> None:
    """Show approved source coverage alongside factual retained and loaded evidence."""
    try:
        typer.echo(json.dumps(source_status(dataset), indent=2, sort_keys=True, default=str))
    except (SQLAlchemyError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from None


@app.command("audit")
def audit_command(
    hashes: bool = typer.Option(
        False,
        "--hashes",
        help="Also calculate SHA-256 checksums; slower but still read-only.",
    ),
) -> None:
    """Inventory known Congressional/GovInfo legacy roots without changing source files."""
    with render_spinner("Scanning legislative legacy artifacts") as report:
        result = audit_leg(hash_files=hashes, report=report)
    typer.echo(
        json.dumps(
            {
                "summary": result["summary"],
                "roots": result["roots"],
                "report": result["report"],
            },
            indent=2,
            sort_keys=True,
        )
    )


@app.command("validate")
def validate_command(
    dataset: str = typer.Argument(
        "billstatus", help="Read-only validator; currently billstatus."
    ),
    sample: int = typer.Option(
        2, min=1, max=20, help="XML files to parse from each archive."
    ),
    official: bool = typer.Option(
        False,
        help="Compare one Congress's cached listing files to live GovInfo directory JSON.",
    ),
    congress: int | None = typer.Option(
        None, min=1, max=LAST_CONGRESS, help="Congress to compare when using --official."
    ),
    all_congresses: bool = typer.Option(
        False,
        "--all",
        help="Compare every Congress available in the local BILLSTATUS cache.",
    ),
) -> None:
    """Validate a legacy collection before any artifact admission or ingestion."""
    if dataset != "billstatus":
        raise typer.BadParameter("only billstatus is available today")
    if official and congress is None and not all_congresses:
        raise typer.BadParameter("--official requires --congress or --all")
    if (congress is not None or all_congresses) and not official:
        raise typer.BadParameter("--congress and --all require --official")
    if congress is not None and all_congresses:
        raise typer.BadParameter("choose either --congress or --all")
    congresses = (
        (congress,)
        if congress is not None
        else tuple(range(108, 120))
        if all_congresses
        else ()
    )
    with render_spinner("Validating legacy GovInfo BILLSTATUS") as report:
        result = validate_billstatus(
            sample=sample, official_congresses=congresses, report=report
        )
    output = {"summary": result["summary"], "report": result["report"]}
    if "official_comparison" in result:
        output["official_comparison"] = result["official_comparison"]
    typer.echo(json.dumps(output, indent=2, sort_keys=True))


@app.command("plan")
def plan_command(
    dataset: str = typer.Argument(
        "billstatus", help="Review-only planner; currently billstatus."
    ),
    congress: int = typer.Option(119, min=1, max=LAST_CONGRESS),
) -> None:
    """Create an exact disabled bulk backfill plan; never download its files."""
    if dataset != "billstatus":
        raise typer.BadParameter("only billstatus is available today")
    with render_spinner("Planning GovInfo BILLSTATUS backfill") as report:
        result = plan_billstatus_backfill(congress=congress, report=report)
    storage = dict(result["storage"])
    storage["object_count"] = len(storage.pop("objects", []))
    typer.echo(
        json.dumps(
            {
                "contract": result["contract"],
                "congress": result["congress"],
                "files": len(result["files"]),
                "storage": storage,
                "report": result["report"],
                "next": result["next"],
            },
            indent=2,
            sort_keys=True,
        )
    )


@app.command("backfill-billstatus")
def backfill_billstatus_command(
    congress: int = typer.Option(119, min=1, max=LAST_CONGRESS),
) -> None:
    """Download approved official BILLSTATUS XML into local ZIP archives."""
    with render_spinner("Backfilling approved GovInfo BILLSTATUS files") as report:
        result = backfill_billstatus_missing(congress, report)
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("reconcile")
def reconcile_command(
    dataset: str = typer.Argument(
        "billstatus", help="Read-only reconciler; currently billstatus."
    ),
    congress: int = typer.Option(118, min=1, max=LAST_CONGRESS),
    limit: int | None = typer.Option(
        None,
        min=1,
        help="Inspect at most this many XML bills; omit for the complete Congress.",
    ),
) -> None:
    """Compare validated BILLSTATUS identities to canonical Postgres bill keys without loading facts."""
    if dataset != "billstatus":
        raise typer.BadParameter("only billstatus is available today")
    with render_spinner("Reconciling validated GovInfo BILLSTATUS") as report:
        result = reconcile_billstatus(congress=congress, limit=limit, report=report)
    typer.echo(
        json.dumps(
            {
                "congress": congress,
                "summary": result["summary"],
                "groups": result["groups"],
                "malformed": len(result["malformed"]),
                "report": result["report"],
                "next": result["next"],
            },
            indent=2,
            sort_keys=True,
        )
    )


@app.command("reconcile-openstates-votes")
def reconcile_openstates_votes_command(
    congress: int = typer.Option(118, min=1, max=LAST_CONGRESS),
) -> None:
    """Reconcile OpenStates vote-event coverage with canonical roll calls."""
    typer.echo(
        json.dumps(reconcile_openstates_votes(congress), indent=2, sort_keys=True)
    )


@app.command("load-billstatus")
def load_billstatus_command(
    congress: int = typer.Option(118, min=1, max=LAST_CONGRESS),
    limit: int | None = typer.Option(
        None,
        min=1,
        help="Maximum XML bills to load; omit only after a successful smoke load.",
    ),
    batch_size: int = typer.Option(
        500,
        min=1,
        max=5000,
        help="Bills per committed transaction; reruns are idempotent.",
    ),
    allow_partial: bool = typer.Option(
        False,
        help="Allow a validated but incomplete local cache, such as the 119th Congress.",
    ),
) -> None:
    """Load validated local GovInfo BILLSTATUS relationships with artifact lineage."""
    try:
        with render_spinner("Loading validated GovInfo BILLSTATUS") as report:
            result = load_billstatus(
                congress=congress,
                limit=limit,
                batch_size=batch_size,
                allow_partial=allow_partial,
                report=report,
            )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("sync-billstatus")
def sync_billstatus_command(
    congress: list[int] = typer.Option(
        None, help="Congress to sync (repeatable); default is every Congress GovInfo lists."
    ),
    bill_type: list[str] = typer.Option(
        None, help="Bill type (repeatable): hr, s, hres, sres, hjres, sjres, hconres, sconres."
    ),
    download_only: bool = typer.Option(
        False, help="Download and register the zips without loading bills."
    ),
    batch_size: int = typer.Option(
        500, min=1, max=5000, help="Bills per committed transaction; reruns resume."
    ),
) -> None:
    """Download GovInfo BILLSTATUS into DATA_ROOT, inventory it, and load bills (idempotent).

    Exit code 0: complete. 1: failed (a rerun resumes). 2: loaded, but coverage is
    incomplete (see `incomplete_zips` and `malformed_members` in the output).
    """
    try:
        with render_spinner("Syncing GovInfo BILLSTATUS") as report:
            connector = BillStatusConnector(
                congress or None,
                tuple(bill_type) if bill_type else BILL_TYPES,
                batch_size=batch_size,
                download_only=download_only,
                report=report,
            )
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
        typer.secho(f"sync-billstatus failed: {exc}", err=True, fg=typer.colors.RED)
        typer.echo("Nothing is lost: rerun the same command to resume.", err=True)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))
    if connector.result.get("partial"):
        raise typer.Exit(2)


@app.command("sync-bill-text")
def sync_bill_text_command(
    congress: list[int] = typer.Option(
        None, help="Congress to sync (repeatable); default is every Congress GovInfo lists from the 113th."
    ),
    session: list[int] = typer.Option(
        None, help="Session to sync (repeatable): 1 or 2; default is every session GovInfo lists."
    ),
    bill_type: list[str] = typer.Option(
        None, help="Bill type (repeatable): hr, s, hres, sres, hjres, sjres, hconres, sconres."
    ),
    download_only: bool = typer.Option(
        False, help="Download and register the zips without loading bill text."
    ),
    batch_size: int = typer.Option(
        200, min=1, max=5000, help="Versions per committed transaction; reruns resume."
    ),
) -> None:
    """Download GovInfo BILLS XML into DATA_ROOT, inventory it, and load every version (idempotent).

    Exit code 0: complete. 1: failed (a rerun resumes). 2: loaded, but something needs a look
    (see `unknown_bills`, `incomplete_zips` and `malformed_members` in the output).
    """
    try:
        with render_spinner("Syncing GovInfo BILLS text") as report:
            connector = BillTextConnector(
                congress or None,
                tuple(bill_type) if bill_type else BILL_TYPES,
                tuple(session) if session else None,
                batch_size=batch_size,
                download_only=download_only,
                report=report,
            )
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
        typer.secho(f"sync-bill-text failed: {exc}", err=True, fg=typer.colors.RED)
        typer.echo("Nothing is lost: rerun the same command to resume.", err=True)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))
    if connector.result.get("partial"):
        raise typer.Exit(2)


@app.command("sync-committee-membership")
def sync_committee_membership_command() -> None:
    """Download committee YAML into DATA_ROOT and load current membership (idempotent).

    Exit code 0: complete. 1: failed (a rerun is safe; retained files are not overwritten).
    2: loaded, but a BioGuide on the roster is not a person yet (see ``unknown_bioguide_ids``).
    """
    try:
        with render_spinner("Syncing committee membership") as report:
            connector = CommitteeMembershipConnector(report=report)
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
        typer.secho(f"sync-committee-membership failed: {exc}", err=True, fg=typer.colors.RED)
        typer.echo("Nothing is lost: rerun the same command to resume.", err=True)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))
    if connector.result.get("partial"):
        raise typer.Exit(2)


@app.command("sync-congress-bills")
def sync_congress_bills_command(
    congress: list[int] = typer.Option(
        None,
        help="Congress to sync (repeatable). Default is 106 and 107, the 2000-2002 gap. 108 and later are refused.",
    ),
    limit: int = typer.Option(
        None, min=1, help="Stop after this many bills in each Congress. For a trial run."
    ),
) -> None:
    """Download Congress.gov bills from before GovInfo's files and load them.

    Exit code 0: complete. 1: failed (a rerun skips a bill already in the database).
    2: finished, but a bill part Congress.gov could not serve is listed in
    ``failed_parts``. A rerun tries that part again and does not stop the rest.
    """
    from .catalog import sync_inventory
    from .ingestion.congress_bills import CongressBillConnector
    from .ingestion.connector import run_connector

    sync_inventory()
    try:
        with render_spinner("Syncing Congress.gov bills") as report:
            connector = CongressBillConnector(
                tuple(congress) if congress else None,
                limit=limit,
                report=report,
            )
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
        typer.secho(f"sync-congress-bills failed: {exc}", err=True, fg=typer.colors.RED)
        typer.echo("Nothing already loaded is lost: rerun the same command to resume.", err=True)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))
    if connector.result.get("partial"):
        raise typer.Exit(2)


@app.command("sync-executive-business")
def sync_executive_business_command(
    kind: str = typer.Argument(..., help="nomination, treaty, amendment or amendment-text."),
    congress: list[int] = typer.Option(..., help="Congress to sync (repeatable): nominations and amendments from 97, treaties from 81, amendment-text from 108."),
) -> None:
    """Load or refresh the nominations, treaties or older amendments of a Congress from Congress.gov. Records that did not change are skipped.

    Amendments since 2003 come with `sync-billstatus`, which leaves out those to treaties: `amendment` reads just these from the 108th Congress on.
    amendment-text adds the addresses of their printed texts, which those files leave out.

    Exit code 0: complete. 1: failed; a rerun goes on where it stopped. 2: finished, but a record could not be read or a new field appeared.
    """
    from .catalog import sync_inventory
    from .ingestion.connector import run_connector
    from .ingestion.executive_business import ExecutiveBusinessConnector

    sync_inventory()
    incomplete = False
    for number in congress:
        try:
            with render_spinner(f"Syncing {kind} records of Congress {number}") as report:
                connector = ExecutiveBusinessConnector(kind, number, report=report)
                run_connector(connector)
        except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
            typer.secho(f"sync-executive-business failed: {exc}", err=True, fg=typer.colors.RED)
            typer.echo("Nothing already loaded is lost: rerun the same command to resume.", err=True)
            raise typer.Exit(1) from None
        typer.echo(json.dumps(connector.result, sort_keys=True))
        incomplete |= not connector.result["complete"] or bool(connector.result["unknown_fields"])
    if incomplete:
        raise typer.Exit(2)


@app.command("load-amendment-words")
def load_amendment_words_command(
    congress: list[int] = typer.Option(..., help="Congress to load (repeatable), from 104 (1995)."),
) -> None:
    """Cut the words of each Senate amendment out of the Congressional Record we hold. Needs no network; a rerun replaces the Congress.

    Run `sync-executive-business` for the amendments first: it brings the page of each. Amendments whose words are not found are named in the result.
    """
    from .ingestion.amendment_words import AmendmentWordsConnector
    from .ingestion.connector import run_connector

    for number in congress:
        try:
            with render_spinner(f"Reading the amendments of Congress {number}") as report:
                connector = AmendmentWordsConnector(number, report=report)
                run_connector(connector)
        except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
            typer.secho(f"load-amendment-words failed: {exc}", err=True, fg=typer.colors.RED)
            typer.echo("The words loaded before are kept: rerun the same command.", err=True)
            raise typer.Exit(1) from None
        typer.echo(json.dumps(connector.result, sort_keys=True))


@app.command("sync-federal-register")
def sync_federal_register_command(
    year: list[int] = typer.Option(..., help="Year to sync (repeatable), from 1994."),
    again: bool = typer.Option(False, "--again", help="Read every day of the year once more, to pick up late corrections."),
) -> None:
    """Load or refresh the rules, proposed rules, notices and presidential documents of the Federal Register. No key is needed.

    Exit code 0: complete. 1: failed; a rerun goes on where it stopped. 2: finished, but a day could not be read or a new field appeared.
    """
    from .catalog import sync_inventory
    from .ingestion.connector import run_connector
    from .ingestion.federal_register import FederalRegisterConnector, years_to_read

    sync_inventory()
    incomplete = False
    for number in years_to_read(year, datetime.now(UTC).date()):
        try:
            with render_spinner(f"Syncing the Federal Register of {number}") as report:
                connector = FederalRegisterConnector(number, again=again, report=report)
                run_connector(connector)
        except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
            typer.secho(f"sync-federal-register failed: {exc}", err=True, fg=typer.colors.RED)
            typer.echo("Nothing already loaded is lost: rerun the same command to resume.", err=True)
            raise typer.Exit(1) from None
        typer.echo(json.dumps(connector.result, sort_keys=True))
        incomplete |= not connector.result["complete"] or bool(connector.result["unknown_fields"])
    if incomplete:
        raise typer.Exit(2)


@app.command("sync-cfr")
def sync_cfr_command(year: list[int] = typer.Option(..., help="Yearly edition to sync (repeatable), from 1996.")) -> None:
    """Load or refresh a yearly edition of the Code of Federal Regulations from GovInfo. No key is needed.

    Exit code 0: complete. 1: failed; a rerun goes on where it stopped. 2: finished, but a volume is missing or could not be read.
    """
    from .catalog import sync_inventory
    from .ingestion.cfr import CfrConnector
    from .ingestion.connector import run_connector

    sync_inventory()
    incomplete = False
    for edition in year:
        try:
            with render_spinner(f"Syncing the Code of Federal Regulations of {edition}") as report:
                connector = CfrConnector(edition, report=report)
                run_connector(connector)
        except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
            typer.secho(f"sync-cfr failed: {exc}", err=True, fg=typer.colors.RED)
            typer.echo("Nothing already loaded is lost: rerun the same command to resume.", err=True)
            raise typer.Exit(1) from None
        typer.echo(json.dumps(connector.result, sort_keys=True))
        incomplete |= not connector.result["complete"]
    if incomplete:
        raise typer.Exit(2)


@app.command("sync-laws")
def sync_laws_command(
    volume: list[int] = typer.Option([], help="Only this volume of the Statutes at Large (repeatable)."),
    congress: list[int] = typer.Option([], help="Only the single laws of this Congress (repeatable), from the 113th."),
) -> None:
    """Load or refresh the laws as passed, 1789 to today, from GovInfo. Without options: every file, newest first. No key is needed.

    Exit code 0: complete. 1: the publisher's list could not be read. 2: finished, but a file failed; a rerun asks only for what is missing or new.
    """
    from .catalog import sync_inventory
    from .ingestion.connector import run_connector
    from .ingestion.laws import LawsConnector, every_package
    from .providers.govinfo import GovInfoLaws, GovInfoNotFound

    sync_inventory()
    client, done, saved = GovInfoLaws(), 0, 0
    failed: list[str] = []
    not_yet: list[int] = []
    try:
        if volume or congress:
            packages = [client.volume(number) for number in volume]
            for number in sorted(set(congress), reverse=True):
                try:
                    packages += client.congress(number)
                except GovInfoNotFound:
                    if not may_be_unpublished(number, days=FIRST_LAW_DAYS):
                        raise
                    not_yet.append(number)
        else:
            with render_spinner("Reading the publisher's list of laws"):
                packages = list(every_package(client))
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"sync-laws failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    for number, package in enumerate(packages, start=1):
        try:
            with render_spinner(f"{package.name}, file {number} of {len(packages)}") as report:
                connector = LawsConnector(package, report=report)
                run_connector(connector)
            done, saved = done + 1, saved + connector.result["saved"]
        except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
            failed.append(f"{package.name}: {exc}")
            typer.secho(failed[-1], err=True, fg=typer.colors.RED)
    typer.echo(json.dumps({"listed": len(packages), "held": done, "saved": saved, "failed": failed, "not_published_yet": not_yet}, sort_keys=True))
    if failed:
        typer.echo("What is loaded stays: rerun the same command for the rest.", err=True)
        raise typer.Exit(2)


@app.command("sync-us-code")
def sync_us_code_command(
    year: list[int] = typer.Option([], help="Only this yearly edition (repeatable), from 1994."),
    current: bool = typer.Option(False, "--current", help="Only the releases of the Law Revision Counsel: the Code as it stands now and after recent laws."),
) -> None:
    """Load or refresh the U.S. Code: what the law says now, and every yearly edition since 1994. Without options: everything, newest first. No key is needed.

    Exit code 0: complete. 1: the publisher's list could not be read. 2: finished, but a title or an edition failed; a rerun asks only for what is missing or new.
    """
    from datetime import UTC, datetime

    from .catalog import sync_inventory
    from .ingestion.connector import run_connector
    from .ingestion.usc import UscConnector
    from .providers.govinfo import GovInfoNotFound
    from .providers.uscode import FIRST_YEAR, UsCode

    sync_inventory()
    client, this_year = UsCode(), datetime.now(UTC).year
    try:
        releases = client.releases() if current or not year else []
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"sync-us-code failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    editions = [*releases, *(year or ([] if current else range(this_year, FIRST_YEAR - 1, -1)))]
    failed: list[str] = []
    for number, edition in enumerate(editions, start=1):
        name = edition if isinstance(edition, int) else edition.name
        try:
            with render_spinner(f"U.S. Code {name}, edition {number} of {len(editions)}") as report:
                connector = UscConnector(edition, client=client, report=report)
                run_connector(connector)
            typer.echo(json.dumps(connector.result, sort_keys=True))
            if not connector.result["complete"]:
                failed.append(f"{name}: not complete")
        except GovInfoNotFound as exc:
            if not year and isinstance(edition, int) and edition >= this_year - 1:
                typer.echo(f"{name}: not published yet")
                continue
            failed.append(f"{name}: {exc}")
            typer.secho(failed[-1], err=True, fg=typer.colors.RED)
        except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
            failed.append(f"{name}: {exc}")
            typer.secho(failed[-1], err=True, fg=typer.colors.RED)
    typer.echo(json.dumps({"editions": len(editions), "failed": failed}, sort_keys=True))
    if failed:
        typer.echo("What is loaded stays: rerun the same command for the rest.", err=True)
        raise typer.Exit(2)


@app.command("recover-congress-bills")
def recover_congress_bills_command(
    endpoint: list[str] = typer.Option(
        None,
        "--endpoint",
        help="Known failed endpoint key to retry (repeatable). Default retries the checked-in five-key manifest.",
    ),
) -> None:
    """Retry only the five recorded Congress.gov publisher failures.

    This command never enumerates a Congress bill list.  It keeps the two
    list-backed bills partial until their detail response is available.
    """
    from .catalog import sync_inventory
    from .ingestion.congress_bills import CongressBillConnector
    from .ingestion.connector import run_connector

    sync_inventory()
    try:
        with render_spinner("Recovering Congress.gov bill endpoints") as report:
            connector = CongressBillConnector(
                report=report,
                recovery_keys=tuple(endpoint) if endpoint else (),
            )
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
        typer.secho(f"recover-congress-bills failed: {exc}", err=True, fg=typer.colors.RED)
        typer.echo("Nothing already retained is lost; rerun the same endpoint after Congress.gov repairs it.", err=True)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))
    if connector.result.get("partial"):
        raise typer.Exit(2)


@app.command("link-vote-bills")
def link_vote_bills(
    congress: list[int] | None = typer.Option(None, "--congress", help="Repeatable; default: every Congress since the 101st."),
) -> None:
    """Link stored House and Senate roll calls to the bills they officially name. Downloads nothing."""
    congresses = congress or list(range(FIRST_VOTES_CONGRESS, LAST_CONGRESS + 1))
    with connect() as conn:
        report = {
            "house_linked": link_house_bills(conn, congresses),
            "senate_linked": link_senate_bills(conn, congresses),
        }
    typer.echo(json.dumps(report, sort_keys=True))


@app.command("prune-provider-votes")
def prune_provider_votes_command() -> None:
    """Remove OpenStates leftover votes where the official roll-call file is complete. Downloads nothing."""
    with connect() as conn:
        removed = prune_provider_votes(conn)
    typer.echo(json.dumps({"removed": removed}))


@app.command("classify-votes")
def classify_votes_command() -> None:
    """Classify stored roll calls into versioned vote_kind values and report any 'other' questions."""
    with connect() as conn:
        report = classify_roll_calls(conn)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@app.command("refresh-congress")
def refresh_congress_command(
    congress: list[int] | None = typer.Option(
        None, "--congress", help="Repeatable; default: the current Congress, and the previous one during its first 180 days."
    ),
    skip: list[str] | None = typer.Option(
        None, "--skip", help="Repeatable step name to skip when resuming."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Print the ordered refresh plan without executing or downloading."
    ),
    continue_on_error: bool = typer.Option(
        False, "--continue-on-error", help="Continue remaining steps even if one fails."
    ),
) -> None:
    """Run (or preview) the ordered federal Congress refresh pipeline (R6)."""
    targets = congress or list(congresses_to_refresh())
    from .refresh_sources import only_one_refresh

    try:
        with contextlib.nullcontext() if dry_run else only_one_refresh(lambda text: typer.echo(text, err=True)):
            report = run_refresh_congress(
                targets,
                skip=skip or (),
                dry_run=dry_run,
                stop_on_error=not continue_on_error,
            )
    except ValueError as exc:
        typer.secho(f"refresh-congress error: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(report, indent=2, sort_keys=True))
    if report["status"] == "failed":
        raise typer.Exit(1)
    if report["status"] == "partial":
        raise typer.Exit(2)


@app.command("expire-stale-runs")
def expire_stale_runs_command(
    older_than_hours: int = typer.Option(24, "--older-than-hours", min=1, help="Minimum age in hours."),
    dataset: str | None = typer.Option(None, "--dataset", help="Optional dataset_id filter."),
) -> None:
    """Mark dead 'running' rows in ingest.run older than the cutoff as failed (R11). Downloads nothing."""
    with connect() as conn:
        report = expire_stale_runs(conn, older_than_hours=older_than_hours, dataset_id=dataset)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@app.command("sync-voteview")
def sync_voteview_command() -> None:
    """Download Voteview ideology and the roll-call index into DATA_ROOT and load them.

    Exit code 0: complete. 1: failed (a rerun is safe; retained files are not overwritten).
    2: loaded, but a House or Senate ICPSR is unknown or a BioGuide disagrees
    (see ``unlinked_members`` and ``bioguide_disagreements``). A President with no
    person does not do this. NOMINATE stays Voteview's measurement.
    """
    try:
        with render_spinner("Syncing Voteview") as report:
            connector = VoteviewConnector(report=report)
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
        typer.secho(f"sync-voteview failed: {exc}", err=True, fg=typer.colors.RED)
        typer.echo("Nothing is lost: rerun the same command to resume.", err=True)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))
    if connector.result.get("partial"):
        raise typer.Exit(2)


@app.command("load-early-house-votes")
def load_early_house_votes_command(
    congress: list[int] = typer.Option(None, "--congress", help="101 to 107 (repeatable); default is all seven."),
) -> None:
    """Load how each House member voted in 1990-2002, which the Clerk published without member ids.

    Votes come from Voteview and join on its member numbers. Each roll call is compared with the Clerk's totals,
    and nothing is saved when more than 2% differ. Run sync-votes and sync-voteview first.
    """
    from .ingestion.early_house_votes import EarlyHouseVotesConnector
    from .providers.voteview_votes import FIRST_CONGRESS as first
    from .providers.voteview_votes import LAST_CONGRESS as last

    try:
        for number in congress or range(first, last + 1):
            with render_spinner(f"House member votes, Congress {number}") as report:
                connector = EarlyHouseVotesConnector(congress=number, report=report)
                run_connector(connector)
            typer.echo(json.dumps(connector.result, sort_keys=True, default=str))
    except (OSError, RuntimeError, ValueError, httpx.HTTPError, psycopg.Error, SQLAlchemyError) as exc:
        typer.secho(f"load-early-house-votes failed: {exc} (finished Congresses are kept; a rerun is safe)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None


@app.command("sync-votes")
def sync_votes_command(
    chamber: str = typer.Option("house", help=f"Chamber to sync: {', '.join(VOTE_CONNECTORS)}."),
    congress: list[int] = typer.Option(
        None, help="Congress to sync (repeatable); default is every Congress from the 101st (Senate 1989, House 1990)."
    ),
    download_only: bool = typer.Option(
        False, help="Download and register the files without loading roll calls."
    ),
    batch_size: int = typer.Option(
        50, min=1, max=1000, help="Roll calls per committed transaction; reruns resume."
    ),
    pace: float = typer.Option(
        0.25, min=0.0, help="Seconds between requests to the origin."
    ),
) -> None:
    """Download official roll-call votes into DATA_ROOT, inventory them, and load them (idempotent).

    Rerun cost: even when nothing changed, a rerun makes one paced request per roll call to check the
    origin and hashes each retained file (House: about 15,600 files for Congresses 108-119, roughly 2 hours
    at the default 0.25 s pace; Senate: about 8,200 files, roughly 1 hour). Use --congress to rerun one
    Congress.

    Exit code 0: complete. 1: failed (a rerun resumes). 2: loaded, but something needs a look (see
    `unresolved_bioguide_ids` / `unresolved_lis_member_ids`, `failed`, `malformed`, `unlisted` and
    `disagreements_with_menu` in the output).
    """
    factory = VOTE_CONNECTORS.get(chamber)
    if factory is None:
        raise typer.BadParameter(
            f"no connector for {chamber!r}; available: {', '.join(VOTE_CONNECTORS)}", param_hint="--chamber"
        )
    try:
        with render_spinner(f"Syncing {chamber} roll-call votes") as report:
            connector = factory(
                congress or None,
                batch_size=batch_size,
                download_only=download_only,
                report=report,
                download_pace_seconds=pace,
            )
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, psycopg.Error, SQLAlchemyError) as exc:
        typer.secho(f"sync-votes failed: {exc}", err=True, fg=typer.colors.RED)
        typer.echo("Nothing is lost: rerun the same command to resume.", err=True)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))
    if connector.result.get("partial"):
        raise typer.Exit(2)


@app.command("load-openstates-people")
def load_openstates_people_command() -> None:
    """Seed canonical federal people from the provisioned OpenStates snapshot."""
    with render_spinner("Loading OpenStates federal people baseline"):
        result = load_openstates_federal_people()
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("merge-people")
def merge_people_command(
    dry_run: bool = typer.Option(False, "--dry-run", help="Do everything, then roll it back."),
) -> None:
    """Apply reviewed same-person exceptions from inventory/identity_exceptions.yaml (ADR-0005)."""
    with connect() as conn, conn.transaction(force_rollback=dry_run):
        results = merge_reviewed_people(conn)
    typer.echo(json.dumps({"dry_run": dry_run, "merges": results}, indent=2, sort_keys=True, default=str))


@app.command("apply-corrections")
def apply_corrections_command(
    dry_run: bool = typer.Option(False, "--dry-run", help="Do everything, then roll it back."),
) -> None:
    """Join people confirmed to have two records and store the known errors of publishers (inventory/corrections, ADR 0018)."""
    with connect() as conn, conn.transaction(force_rollback=dry_run):
        result = apply_corrections(conn)
    typer.echo(json.dumps({"dry_run": dry_run, **result}, indent=2, sort_keys=True, default=str))


@app.command("resolve")
def resolve_command(
    dry_run: bool = typer.Option(False, "--dry-run", help="Report what would change, then roll it back."),
    entity: str | None = typer.Option(None, help="Resolve only 'person' or 'geography'; default both."),
) -> None:
    """Show each person and geography the winning name assertion (ADR-0005). The only writer of those names.

    Deterministic and idempotent: a rerun on a resolved warehouse changes nothing. Fails, naming
    the source, when assertions exist that inventory/precedence.yaml does not rank.
    """
    if entity is not None and entity not in ENTITIES:
        raise typer.BadParameter(f"choose from {', '.join(ENTITIES)}", param_hint="--entity")
    if precedence_differs():
        typer.secho(
            "inventory/precedence.yaml differs from the catalog, so resolve would use stale ranks. "
            "Run `research-db init-db` to sync it, then resolve again.",
            err=True,
            fg=typer.colors.RED,
        )
        raise typer.Exit(1)
    results: list[dict] = []
    try:
        with connect() as conn:
            for name in [entity] if entity else ENTITIES:
                results.append(resolve_names(conn, name, dry_run=dry_run))
    except UnrankedSource as exc:
        if results:  # earlier entities are already committed (unless dry run): show them
            typer.echo(json.dumps({"dry_run": dry_run, "resolved": results}, indent=2, sort_keys=True, default=str))
        typer.secho(str(exc), err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps({"dry_run": dry_run, "resolved": results}, indent=2, sort_keys=True, default=str))


@app.command("loaded")
def loaded_command(
    dataset: str | None = typer.Option(None, help="Limit to one dataset id."),
) -> None:
    """Show what is loaded: newest successful run per dataset, target and coverage key."""
    typer.echo(json.dumps(loaded_coverage(dataset), indent=2, sort_keys=True, default=str))


@app.command("coverage")
def coverage_command(
    congress: list[int] = typer.Option(None, help="Limit to a Congress (repeatable), from the 108th."),
    refresh_official: bool = typer.Option(False, help="Refetch official counts, ignoring the cache."),
    json_output: bool = typer.Option(False, "--json", help="Print the full JSON report."),
) -> None:
    """Compare official expected counts to loaded rows per Congress (warehouse read-only)."""
    try:
        selected = normalize_congresses(congress or None)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--congress") from exc
    if json_output:  # keep stdout pure JSON so it can be piped
        result = coverage_report(selected, refresh_official)
        typer.echo(json.dumps(result, indent=2, sort_keys=True, default=str))
        return
    with render_progress("Comparing coverage", len(selected)) as advance:
        result = coverage_report(selected, refresh_official, advance)
    typer.echo(format_table(result))


@app.command("datasets")
def datasets_command(
    state: str | None = typer.Option(
        None, "--state", help="Show only done, partial, ready, gated, needs_contract or needs_source."
    ),
    universe: bool = typer.Option(
        False, "--universe", help="List every known dataset: roadmap, registered, candidate and excluded."
    ),
) -> None:
    """List every roadmap dataset with its state and next blocking step (no network, no database)."""
    from .dataset_board import board_payload, build_board, build_universe

    if universe:
        rows = build_universe()
        counts: dict[str, int] = {}
        for row in rows:
            counts[row["layer"]] = counts.get(row["layer"], 0) + 1
        typer.echo(json.dumps({"layers": counts, "datasets": rows}, indent=2, sort_keys=True))
        return
    typer.echo(json.dumps(board_payload(build_board(), state), indent=2, sort_keys=True))


@app.command("find-dataset")
def find_dataset_command(
    words: list[str] = typer.Argument(..., help="Words to look for, for example: poverty county. All must match; the start of a word is enough."),
    limit: int = typer.Option(10, "--limit", min=1, max=200, help="Datasets and guides to list."),
    as_json: bool = typer.Option(False, "--json", help="JSON instead of text."),
    published: bool = typer.Option(False, "--published", help="Search what federal agencies publish instead, held by us or not. Reads the database."),
) -> None:
    """Find which data we hold on a subject, its table and its guide (no network, no database)."""
    from .find_dataset import find_datasets, render_published, render_text

    try:
        if published:
            from .repositories.published_datasets import search_published

            with connect() as conn:
                found = search_published(conn, words, limit=limit)
            typer.echo(json.dumps(found, indent=2) if as_json else render_published(found))
            return
        found = find_datasets(words, limit=limit)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from None
    except psycopg.Error as exc:
        typer.secho(f"find-dataset failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(found, indent=2) if as_json else render_text(found))


@app.command("person-join-status")
def person_join_status_command() -> None:
    """Show which politician-join sources are still gated, and why."""
    typer.echo(json.dumps(person_join_status(), indent=2, sort_keys=True))


@app.command("load-legislators")
def load_legislators_command() -> None:
    """Download the member YAML into DATA_ROOT and load people and terms (idempotent).

    Reads the latest commit of unitedstates/congress-legislators. It does not
    download committee seats; use sync-committee-membership. A failed run is
    safe to rerun: retained files are never overwritten.
    """
    with render_progress("Loading congress-legislators", 10) as advance:
        connector = LegislatorsConnector(report=advance)
        try:
            run_connector(connector)
        except (OSError, RuntimeError, ValueError) as exc:
            typer.secho(f"Failed: {exc}", err=True, fg=typer.colors.RED)
            raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-executives")
def load_executives_command() -> None:
    """Download executive.yaml at the publisher's latest commit and load U.S. Presidents and Vice Presidents."""
    connector = ExecutivesConnector()
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-executives failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))
    if connector.result.get("conflicts"):
        raise typer.Exit(2)


@app.command("load-fec-summary")
def load_fec_summary_command(
    cycle: int = typer.Option(
        2024,
        "--cycle",
        help="Even-year FEC election cycle (e.g. 2024).",
    ),
) -> None:
    """Download FEC cn/cm/ccl/webl archives for one cycle into DATA_ROOT and stage.fec_row."""
    connector = FecSummaryConnector(cycle=cycle)
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-fec-summary failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-fec-pas2")
def load_fec_pas2_command(
    cycle: int = typer.Option(
        2026,
        "--cycle",
        help="Even-year FEC election cycle (e.g. 2026).",
    ),
) -> None:
    """Download FEC pas2 PAC-to-candidate transfers for one cycle into DATA_ROOT and stage.fec_row."""
    connector = FecPas2Connector(cycle=cycle)
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-fec-pas2 failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-fec-indiv")
def load_fec_indiv_command(
    cycle: int = typer.Option(2026, "--cycle", help="Two-year election cycle, an even year from 1980."),
    reload: bool = typer.Option(False, "--reload", help="Load the cycle again although the FEC's current file is already loaded."),
    blocks: int | None = typer.Option(None, "--blocks", min=1, help="Stop after this many blocks of a million rows; a rerun continues."),
) -> None:
    """Load every itemized contribution by an individual in one cycle, checked value by value against the FEC's file."""
    try:
        from .feedback import spinner
        from .ingestion.fec_individuals import IndividualContributionsConnector
    except ModuleNotFoundError as exc:
        typer.secho(f"load-fec-indiv needs {exc.name}; run `uv sync --extra ingest`", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    try:
        apply_migrations()
        with spinner(f"Loading contributions {cycle}") as update:
            connector = IndividualContributionsConnector(cycle, reload=reload, blocks=blocks, report=update)
            run_connector(connector)
    except Exception as exc:
        typer.secho(f"load-fec-indiv failed: {exc} (finished blocks are kept; a rerun continues)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(connector.result, default=str))


@app.command("load-irs-990")
def load_irs_990_command(
    year: int = typer.Option(2025, "--year", min=2015, max=2100, help="IRS TEOS index year."),
    limit: int = typer.Option(
        500, "--limit", min=1, max=5000, help="Maximum 990 index rows to stream in this run."
    ),
    all_rows: bool = typer.Option(
        False,
        "--all-rows",
        help="Download and COPY-load the entire year's IRS TEOS index CSV (~93 MB, ~500k returns).",
    ),
) -> None:
    """Stream IRS Form 990 nonprofit index rows into DATA_ROOT, core.organization (by EIN), and core.document."""
    connector = Irs990Connector(year=year, limit=limit, all_rows=all_rows)
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-irs-990 failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("chunk-bills")
def chunk_bills_command(
    congress: list[int] | None = typer.Option(
        None, "--congress", help="Repeatable; default is every loaded Congress."
    ),
    limit: int | None = typer.Option(
        None, "--limit", min=1, help="Maximum bill-text documents to chunk in this run."
    ),
    rebuild: bool = typer.Option(
        False, "--rebuild", help="Re-chunk documents that already have chunks (no embeddings)."
    ),
) -> None:
    """Split retained GovInfo BILLS XML into clause-level core.document_chunk rows."""
    with connect() as conn, render_spinner("Chunking bill text") as note:
        report = chunk_bills(conn, congresses=congress, limit=limit, rebuild=rebuild, advance=note)
    typer.echo(json.dumps(report, indent=2, sort_keys=True, default=str))
    if report["failures"]:
        raise typer.Exit(2)


@app.command("pack-acs-districts")
def pack_acs_districts_command(
    release_year: int = typer.Option(2024, "--release-year", help="ACS 5-year release; 2024 only until reviewed."),
    table: list[str] | None = typer.Option(None, "--table", help="Repeatable table id, e.g. B01001; default all retained."),
    limit: int | None = typer.Option(None, "--limit", min=1, help="Maximum tables in this run."),
) -> None:
    """Pack retained ACS Detailed Tables into fact.acs_table_row for congressional districts (no download)."""
    from .ingestion.acs_packed import PackError, load_acs_packed

    if release_year != 2024:
        raise typer.BadParameter("only the 2024 release is approved (Story 10.4)")
    with render_spinner("Packing ACS district tables") as note:
        try:
            report = load_acs_packed(release_year=release_year, tables=table, limit=limit, report=note)
        except PackError as exc:
            raise typer.BadParameter(str(exc)) from None
    typer.echo(json.dumps(report, indent=2, sort_keys=True, default=str))
    if report["failed"]:
        raise typer.Exit(2)


@app.command("district-metrics")
def district_metrics_command(
    district: str | None = typer.Option(None, "--district", help="Congressional district GEOID, e.g. 0101 (state FIPS + district)."),
    validate: bool = typer.Option(False, "--validate", help="Check the registry against the live ACS field catalog."),
) -> None:
    """Validate the curated district metric registry, or print one district's metrics (descriptive, with margins)."""
    from .district_metrics import (
        evaluate,
        load_registry,
        precision_band,
        validate_registry,
    )
    from .repositories import acs_table_row as repo

    registry = load_registry()
    with connect() as conn:
        labels = repo.catalog_labels(conn, int(registry["period"]["release_year"]))
        problems = validate_registry(registry, labels)
        if validate or problems:
            typer.echo(json.dumps({"valid": not problems, "problems": problems}, indent=2))
            if problems:
                raise typer.Exit(2)
            return
        if not district:
            raise typer.BadParameter("give --district or --validate")
        facts = repo.district_facts(conn, int(registry["period"]["release_year"]), district)
    if not facts:
        raise typer.BadParameter(f"no packed facts for district {district}")
    out = []
    for metric in registry["metrics"]:
        got = evaluate(metric, facts)
        out.append({**got.__dict__, "label": metric["label"], "unit": metric["unit"], "precision": precision_band(got.cv, registry)})
    typer.echo(json.dumps({"district": district, "period": registry["period"], "metrics": out}, indent=2, default=str))


@app.command("command-report")
def command_report_command(
    days: int = typer.Option(7, help="Look back this many days."),
    slow_seconds: float = typer.Option(60.0, help="Flag commands slower than this."),
    as_json: bool = typer.Option(False, "--json", help="Machine-readable output."),
) -> None:
    """Show recorded research-db commands: totals, failures, slow and unfinished runs."""
    from . import command_tracker

    report = command_tracker.build_report(days=days, slow_seconds=slow_seconds)
    typer.echo(json.dumps(report, indent=2, default=str) if as_json else command_tracker.render_text(report))


@app.command("run-report")
def run_report_command(
    days: int = typer.Option(7, "--days", min=1, max=365, help="Look-back window."),
    stale_hours: int = typer.Option(6, "--stale-hours", min=1, help="Flag runs 'running' longer than this."),
    run_id: str | None = typer.Option(None, "--run-id", help="Show the event timeline for one run."),
    as_json: bool = typer.Option(False, "--json", help="Machine-readable output."),
) -> None:
    """Report ingestion health: per-dataset results, failures, stale runs and HTTP problems."""
    from .run_report import build_report, render_text, run_timeline

    with connect() as conn:
        if run_id:
            events = run_timeline(conn, run_id)
            payload = {"run_id": run_id, "events": events}
            text_out = "\n".join(
                f"{e['at']:%H:%M:%S} {e['level']:7} {e['event']}  {e['message']}" for e in events
            )
        else:
            payload = build_report(conn, days=days, stale_hours=stale_hours)
            text_out = render_text(payload)
    typer.echo(json.dumps(payload, indent=2, default=str) if as_json else text_out)


@app.command("bootstrap-upstream")
def bootstrap_upstream_command() -> None:
    """Clone or update the wrapped upstream tools and pinned MCP helpers under vendor/ (any OS)."""
    from .upstream import bootstrap_upstream

    try:
        with render_spinner("Cloning upstream tools") as note:
            outcome = bootstrap_upstream(report=note)
    except RuntimeError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(outcome, indent=2, sort_keys=True))


@app.command("mcp-run")
def mcp_run_command(name: str = typer.Argument(..., help="congress, fec or openstates")) -> None:
    """Start one project MCP server from its pinned vendor clone (stdio; used by .mcp.json)."""
    from .upstream import run_mcp

    try:
        code = run_mcp(name)
    except (RuntimeError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    raise typer.Exit(code)


@app.command("schema-audit")
def schema_audit_command(
    limit: int = typer.Option(25, "--limit", min=1, max=500, help="Rows per finding group."),
    as_json: bool = typer.Option(False, "--json", help="Machine-readable output."),
) -> None:
    """Read-only audit of indexes, keys and column types (catalog statistics only)."""
    from .schema_audit import build_report, render_text

    with connect() as conn:
        payload = build_report(conn, limit=limit)
    typer.echo(json.dumps(payload, indent=2, default=str) if as_json else render_text(payload))


@app.command("entity-profile")
def entity_profile_command(
    person: str | None = typer.Option(None, "--person", help="Person as bioguide:ID or fec:ID."),
    org: str | None = typer.Option(
        None, "--org", help="Organization as ein:ID, uei:ID, senate_lda_registrant:ID or senate_lda_client:ID."
    ),
    limit: int = typer.Option(200, "--limit", min=1, max=5000, help="Maximum evidence rows."),
) -> None:
    """Read-only profile of one person or organization by official identifier (never by name)."""
    if (person is None) == (org is None):
        typer.secho("Give exactly one of --person or --org.", err=True, fg=typer.colors.RED)
        raise typer.Exit(2)
    kind, ref = ("person", person) if person else ("organization", org or "")
    try:
        namespace, external_id = parse_entity_ref(kind, ref)
    except ValueError as exc:
        typer.secho(str(exc), err=True, fg=typer.colors.RED)
        raise typer.Exit(2) from None
    with connect() as conn:
        profile = build_profile(conn, kind, namespace, external_id, limit)
    typer.echo(json.dumps(profile, indent=2, sort_keys=True, default=str))
    if profile["status"] == "unresolved":
        raise typer.Exit(1)


@app.command("link-bill-laws")
def link_bill_laws_command() -> None:
    """Record which older bills became law, from Congress.gov files already kept. Downloads nothing."""
    from .ingestion.bill_law_backfill import backfill_laws

    with render_spinner("Linking bills to laws") as report, connect() as conn:
        result = backfill_laws(conn, report)
    typer.echo(json.dumps(result, indent=2))
    if result["unreadable"]:
        raise typer.Exit(2)


@app.command("check-columns")
def check_columns_command(
    dataset: str | None = typer.Option(None, "--dataset", help="One source, for example fec.campaign_finance; default is all."),
    history: bool = typer.Option(False, "--history", help="Every year-to-year change, not only the newest."),
) -> None:
    """Warn when a publisher added or removed columns, by comparing the files already kept. Exit 2: changes found."""
    from .column_check import check

    with render_spinner("Comparing column names"), connect() as conn:
        report = check(conn, dataset, history=history)
    typer.echo(json.dumps(report, indent=2))
    if report["unreadable"]:
        raise typer.Exit(1)
    if report["changes"]:
        raise typer.Exit(2)


@app.command("member-report")
def member_report_command(
    bioguide: str = typer.Argument(..., help="BioGuide id, for example P000197. Names are not accepted."),
    congress: int | None = typer.Option(None, "--congress", help="Congress for the detailed sections; default is the latest served."),
    limit: int = typer.Option(15, "--limit", min=1, max=500, help="Rows in each long list."),
    output: Path | None = typer.Option(None, "--output", help="Write to this file instead of the screen."),
    as_json: bool = typer.Option(False, "--json", help="JSON instead of Markdown."),
) -> None:
    """One member's votes, bills, committees, money, lobbying and district on one page. Reads only."""
    from .member_report import build_member_report, render_markdown

    try:
        with connect() as conn:
            report = build_member_report(conn, bioguide.upper(), congress, limit)
        text = json.dumps(report, indent=2, default=str) if as_json else render_markdown(report)
        if output:
            output.write_text(text, encoding="utf-8")
            typer.echo(f"wrote {output}")
        else:
            typer.echo(text)
    except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn) as exc:
        typer.secho(f"member-report failed: {exc.diag.message_primary or exc}. Build the report views with `research-db build-marts`, then retry.", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    except (LookupError, OSError, ValueError, psycopg.Error) as exc:
        typer.secho(f"member-report failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None


@app.command("law-dossier")
def law_dossier_command(
    law: str = typer.Argument(..., help="Public law as Congress and number, for example 111-148."),
    limit: int = typer.Option(25, "--limit", min=1, max=200, help="Rows in the lists of lobbying clients and rules."),
    output: Path | None = typer.Option(None, "--output", help="Write to this file instead of the screen."),
    as_json: bool = typer.Option(False, "--json", help="JSON instead of Markdown."),
) -> None:
    """One law's passage, votes by party, lobbying, Code sections, rules and cost estimates on one page. Reads only."""
    from .law_dossier import build_law_dossier, render_markdown

    try:
        with connect() as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL statement_timeout = '120s'")
            dossier = build_law_dossier(conn, law, limit)
        text = json.dumps(dossier, indent=2, default=str) if as_json else render_markdown(dossier)
        if output:
            output.write_text(text, encoding="utf-8")
            typer.echo(f"wrote {output}")
        else:
            typer.echo(text)
    except (LookupError, OSError, ValueError, psycopg.Error) as exc:
        typer.secho(f"law-dossier failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    if dossier["problems"]:
        typer.secho(f"Not everything could be read: {', '.join(dossier['problems'])}. The dossier says why.", err=True, fg=typer.colors.YELLOW)
        raise typer.Exit(2)


@app.command("load-govinfo-record")
def load_govinfo_record_command(
    year: int = typer.Option(2024, "--year", min=1994, max=2100, help="Congressional Record year."),
    limit: int = typer.Option(
        1, "--limit", min=1, max=5, help="Maximum daily issues (about 10 MB each) in this run."
    ),
) -> None:
    """Load bounded GovInfo Congressional Record issues into DATA_ROOT and core.document."""
    connector = GovInfoRecordConnector(year=year, limit=limit)
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-govinfo-record failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("backfill-govinfo-record")
def backfill_govinfo_record_command(
    from_year: int = typer.Option(1994, "--from-year", min=1994, max=2100, help="First year (GovInfo has 1994 onward)."),
    to_year: int = typer.Option(2026, "--to-year", min=1994, max=2100, help="Last year."),
    batch: int = typer.Option(6, "--batch", min=1, max=20, help="Issues fetched per batch (about 30 MB each in memory)."),
) -> None:
    """Load every Congressional Record daily issue (debates) for a year range; resumable, text kept, PDFs not."""
    from .ingestion.govinfo_record import backfill

    try:
        result = backfill(from_year, to_year, batch=batch)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"backfill-govinfo-record failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True, default=str))


@app.command("backfill-govinfo-collection")
def backfill_govinfo_collection_command(
    collection: str = typer.Option(..., "--collection", help="GovInfo collection: CRPT (committee reports), PLAW (public laws), CDOC (congressional documents) or BILLS (bill text without XML: 1993-2012 and some later ones)."),
    from_year: int = typer.Option(1993, "--from-year", min=1862, max=2100, help="First year (clamped to the publisher's first year)."),
    to_year: int = typer.Option(2026, "--to-year", min=1862, max=2100, help="Last year."),
    batch: int = typer.Option(100, "--batch", min=1, max=400, help="Packages fetched per batch."),
) -> None:
    """Load every package of a GovInfo collection (MODS + text) for a year range; resumable."""
    from .ingestion.govinfo_collection import backfill

    try:
        result = backfill(collection.upper(), from_year, to_year, batch=batch)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"backfill-govinfo-collection failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True, default=str))


@app.command("load-historical-districts")
def load_historical_districts_command(
    from_congress: int = typer.Option(1, "--from-congress", min=1, max=118, help="First Congress."),
    to_congress: int = typer.Option(118, "--to-congress", min=1, max=118, help="Last Congress (the 119th is the Census set)."),
    download_only: bool = typer.Option(False, "--download-only", help="Retain the files and register them; load nothing."),
) -> None:
    """Load congressional district boundaries for each Congress, 1st to 118th (UCLA/Lewis, MIT licence, about 2.8 GB)."""
    from .ingestion.lewis_districts import LewisDistrictsConnector

    try:
        connector = LewisDistrictsConnector(congresses=list(range(from_congress, to_congress + 1)), download_only=download_only)
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-historical-districts failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-award-districts")
def load_award_districts_command(
    fiscal_year: int = typer.Option(2025, "--fiscal-year", min=2008, max=2100, help="Federal fiscal year; the API starts at 2008."),
    both_scopes: bool = typer.Option(False, "--both-scopes", help="Also load totals by recipient location, not only place of performance."),
) -> None:
    """Load USAspending award totals by congressional district (small API calls, about 1 MB per year)."""
    from .ingestion.award_district import AwardDistrictConnector

    scopes = ("place_of_performance", "recipient_location") if both_scopes else ("place_of_performance",)
    try:
        connector = AwardDistrictConnector(fiscal_year=fiscal_year, scopes=scopes)
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-award-districts failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-federal-awards")
def load_federal_awards_command(
    fiscal_year: int = typer.Option(..., "--fiscal-year", min=2007, help="Federal fiscal year; the publisher's yearly files start with 2007."),
    family: str = typer.Option("both", "--family", help="contracts, assistance (grants, loans, payments) or both."),
) -> None:
    """Download and load every federal award of one year, linked to recipients by official id (1 to 5 GB a year)."""
    try:
        from .ingestion.award_archive import AwardArchiveConnector
    except ModuleNotFoundError as exc:
        typer.secho(f"load-federal-awards needs {exc.name}; run `uv sync --extra ingest`", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    from .providers.usaspending_archive import FAMILIES

    apply_migrations()
    results = []
    try:
        for name in FAMILIES if family == "both" else (family,):
            with render_spinner(f"Loading {name} for fiscal {fiscal_year}") as update:
                connector = AwardArchiveConnector(fiscal_year=fiscal_year, family=name, report=update)
                run_connector(connector)
            results.append(connector.result)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-federal-awards failed: {exc} (a rerun reuses files already downloaded)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(results, indent=2, sort_keys=True, default=str))


@app.command("check-data")
def check_data_command(
    only: list[str] = typer.Option(None, "--only", help="A check id or dataset id; repeat for more."),
    slow: bool = typer.Option(False, "--slow", help="Also run the checks that read whole tables."),
    json_output: bool = typer.Option(False, "--json", help="Print JSON."),
) -> None:
    """Check loaded data for gaps, broken joins, impossible values and wrong totals.

    Exit 2 when a check fails, or when one named with --only finds its data not loaded: an empty table proves nothing.
    """
    from .data_checks import load_checks, render_text, run_checks

    try:
        with render_spinner("Checking the data") as update:
            results = run_checks(load_checks(), only=set(only or ()), slow=slow, report=update)
    except ValueError as exc:
        typer.secho(f"check-data failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(results, indent=2, default=str) if json_output else render_text(results))
    fine = {"pass"} if only else {"pass", "not_loaded"}
    if any(r["status"] not in fine for r in results):
        raise typer.Exit(2)


@app.command("server-calm")
def server_calm_command(
    wait: bool = typer.Option(False, "--wait", help="Hold until it is calm instead of answering at once."),
    limit_minutes: float = typer.Option(None, "--limit-minutes", min=0, help="With --wait: give up after this long."),
) -> None:
    """Say whether heavy work may start now: no backup running, disks and memory not overloaded. Exit 2 when busy."""
    from . import calm

    limit = None if limit_minutes is None else limit_minutes * 60
    ready = calm.wait(typer.echo, limit_seconds=limit) if wait else not calm.busy()
    for reason in [] if ready else calm.busy():
        typer.echo(f"busy: {reason}")
    if not ready:
        raise typer.Exit(2)
    typer.echo("calm")


@app.command("load-house-trades")
def load_house_trades_command(
    year: int = typer.Option(..., "--year", min=2012, help="Filing year; load-house-fd must have loaded its index."),
    workers: int = typer.Option(2, "--workers", min=1, max=8, help="Processes used to read the files."),
) -> None:
    """Load House members' stock trades from their periodic transaction reports."""
    from .ingestion.house_trades import HouseTradesConnector

    try:
        with render_spinner(f"Loading House trades {year}") as update:
            connector = HouseTradesConnector(year=year, workers=workers, report=update)
            run_connector(connector)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-house-trades failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("link-house-trades")
def link_house_trades_command() -> None:
    """Decide the member link of every House trade report again, after member terms change."""
    from .ingestion.house_trades import link_reports

    with connect() as conn:
        counts = link_reports(conn)
        conn.commit()
    typer.echo(json.dumps(counts, indent=2, sort_keys=True))


@app.command("load-senate-trades")
def load_senate_trades_command(
    year: int = typer.Option(..., "--year", min=2012, help="Filing year on efdsearch.senate.gov (2012-present)."),
    limit: int | None = typer.Option(None, "--limit", min=1, help="Optional cap on reports listed for a trial run."),
    rate_limit: float = typer.Option(1.0, "--rate-limit", min=0.0, help="Seconds to pause between requests."),
) -> None:
    """Load Senate members' stock trades from efdsearch.senate.gov PTR HTML pages."""
    from .ingestion.senate_trades import SenateTradesConnector

    try:
        with render_spinner(f"Loading Senate trades {year}") as update:
            connector = SenateTradesConnector(year=year, limit=limit, rate_limit_seconds=rate_limit, report=update)
            run_connector(connector)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-senate-trades failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-misconduct")
def load_misconduct_command(
    refresh: bool = typer.Option(False, "--refresh", help="Download a fresh copy of misconduct.yaml even if one is kept."),
) -> None:
    """Load Congressional misconduct and disciplinary actions from GovTrack (CC0-1.0)."""
    from .ingestion.misconduct import GovTrackMisconductConnector

    try:
        with render_spinner("Loading Congressional misconduct (govtrack/misconduct)") as update:
            connector = GovTrackMisconductConnector(refresh=refresh, report=update)
            run_connector(connector)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-misconduct failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-cdc-places")
def load_cdc_places_command(
    year: int = typer.Option(2025, "--year", min=2021, help="CDC PLACES release year on data.cdc.gov."),
    levels: list[str] | None = typer.Option(None, "--level", help="Geography levels to load (county, tract, zcta, place). Defaults to all."),
    refresh: bool = typer.Option(False, "--refresh", help="Download fresh CSV exports even if copies are kept."),
) -> None:
    """Load CDC PLACES local health outcomes for counties, places, tracts, and ZCTAs."""
    from .ingestion.cdc_places import CdcPlacesConnector

    try:
        with render_spinner(f"Loading CDC PLACES {year}") as update:
            connector = CdcPlacesConnector(
                year=year,
                levels=tuple(levels) if levels else None,
                refresh=refresh,
                report=update,
            )
            run_connector(connector)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-cdc-places failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-dataset-lists")
def load_dataset_lists_command(
    catalogs: list[str] | None = typer.Option(None, "--catalog", help="Agency list to load, such as cms. Defaults to all."),
    accept_short: bool = typer.Option(False, "--accept-short", help="Believe a list that names far fewer datasets than before, and mark the rest as removed."),
) -> None:
    """Load the lists of datasets that federal agencies publish: new, changed and removed ones. Exit 2 when a list is missing or cut off."""
    from .ingestion.published_datasets import PublishedDatasetsConnector

    try:
        with render_spinner("Loading the agencies' dataset lists") as update:
            connector = PublishedDatasetsConnector(tuple(catalogs or ()), accept_short=accept_short, report=update)
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, psycopg.Error) as exc:
        typer.secho(f"load-dataset-lists failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))
    if connector.result["problems"]:
        typer.secho(f"Loaded with gaps: {', '.join(connector.result['problems'])}. Run the same command again; what was loaded stays.", err=True, fg=typer.colors.YELLOW)
        raise typer.Exit(2)


@app.command("load-cdc-mortality")
def load_cdc_mortality_command(
    datasets: list[str] | None = typer.Option(None, "--dataset", help="Datasets to load (leading_causes, weekly_deaths, life_expectancy_tract). Defaults to all."),
    refresh: bool = typer.Option(False, "--refresh", help="Download fresh CSV exports even if copies are kept."),
) -> None:
    """Load CDC NCHS leading causes of death, weekly deaths, and tract life expectancy."""
    from .ingestion.cdc_mortality import CdcMortalityConnector

    try:
        with render_spinner("Loading CDC NCHS mortality & life expectancy") as update:
            connector = CdcMortalityConnector(
                datasets=tuple(datasets) if datasets else None,
                refresh=refresh,
                report=update,
            )
            run_connector(connector)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-cdc-mortality failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-epa-echo")
def load_epa_echo_command(
    refresh: bool = typer.Option(False, "--refresh", help="Download a fresh echo_exporter.zip even if a copy is kept."),
    limit: int | None = typer.Option(None, "--limit", min=1, help="Optional cap on facilities for a trial run."),
) -> None:
    """Load EPA ECHO regulated environmental facilities from echo_exporter.zip."""
    from .ingestion.epa_echo import EpaEchoConnector

    try:
        with render_spinner("Loading EPA ECHO regulated facilities") as update:
            connector = EpaEchoConnector(refresh=refresh, limit=limit, report=update)
            run_connector(connector)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-epa-echo failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-fbi-crime")
def load_fbi_crime_command(
    states: list[str] | None = typer.Option(None, "--state", help="State abbreviations to load (defaults to all 50 states + DC)."),
    from_month: str = typer.Option("01-1985", "--from-month", help="Start month (MM-YYYY)."),
    to_month: str | None = typer.Option(None, "--to-month", help="End month (MM-YYYY); default: the last finished month."),
    refresh: bool = typer.Option(False, "--refresh", help="Download fresh JSON responses even if copies are kept."),
) -> None:
    """Load FBI Crime Data Explorer agencies and monthly state crime series."""
    from .ingestion.fbi_crime import FbiCrimeConnector

    try:
        with render_spinner("Loading FBI Crime Data Explorer") as update:
            connector = FbiCrimeConnector(
                states=tuple(states) if states else None,
                from_month=from_month,
                to_month=to_month,
                refresh=refresh,
                report=update,
            )
            run_connector(connector)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-fbi-crime failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-epa-cases")
def load_epa_cases_command(
    refresh: bool = typer.Option(False, "--refresh", help="Download a fresh case_downloads.zip even if a copy is kept."),
) -> None:
    """Load EPA federal enforcement cases, facilities, penalties, and defendants."""
    from .ingestion.epa_cases import EpaCasesConnector

    try:
        with render_spinner("Loading EPA enforcement cases") as update:
            connector = EpaCasesConnector(refresh=refresh, report=update)
            run_connector(connector)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-epa-cases failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-epa-sdwa")
def load_epa_sdwa_command(
    no_download: bool = typer.Option(False, "--no-download", help="Fail if SDWA_latest_downloads.zip is not already retained."),
) -> None:
    """Load all 11 EPA Safe Drinking Water Act (SDWA) bulk CSV tables."""
    from .ingestion.epa_sdwa import load_epa_sdwa

    try:
        with render_spinner("Loading EPA SDWA drinking water tables") as update:
            result = load_epa_sdwa(download=not no_download, progress=update)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-epa-sdwa failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("load-epa-tri")
def load_epa_tri_command(
    years: list[int] | None = typer.Option(None, "--year", help="Specific reporting year(s) to load (default: all 1987-present)."),
    no_download: bool = typer.Option(False, "--no-download", help="Fail if an annual ZIP is not already retained."),
) -> None:
    """Load EPA Toxics Release Inventory (TRI) Basic Plus files (all 10 file types, 1987-present)."""
    from .ingestion.epa_tri import load_epa_tri

    try:
        with render_spinner("Loading EPA TRI Basic Plus archives") as update:
            results = load_epa_tri(years=years or None, download=not no_download, progress=update)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-epa-tri failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(results, indent=2, sort_keys=True))


@app.command("load-doj-fara")
def load_doj_fara_command(
    no_download: bool = typer.Option(False, "--no-download", help="Fail if FARA bulk ZIPs are not already retained."),
) -> None:
    """Load all 4 DOJ Foreign Agents Registration Act (FARA) bulk CSV tables."""
    from .ingestion.doj_fara import load_doj_fara

    try:
        with render_spinner("Loading DOJ FARA bulk CSV tables") as update:
            result = load_doj_fara(download=not no_download, progress=update)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-doj-fara failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("load-cbo-open-data")
def load_cbo_open_data_command(
    no_download: bool = typer.Option(False, "--no-download", help="Fail if CBO CSV files are not already retained."),
) -> None:
    """Load all 13 official CBO Open Data (US-CBO/cbo-data) CSV datasets across vintages."""
    from .ingestion.cbo_open_data import load_cbo_open_data

    try:
        with render_spinner("Loading CBO Open Data CSV datasets") as update:
            result = load_cbo_open_data(download=not no_download, progress=update)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-cbo-open-data failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("load-court-cases")
def load_court_cases_command(
    year: int = typer.Option(..., "--year", min=1970, help="Year GovInfo gives the case; dense from about 2005."),
    refresh: bool = typer.Option(False, "--refresh", help="Read the listing again to add new and changed cases."),
) -> None:
    """Load the index of federal court cases with published opinions. Needs CONGRESS_API_KEY."""
    from .ingestion.govinfo_courts import CourtCasesConnector

    try:
        with render_spinner(f"Loading court cases {year}") as update:
            connector = CourtCasesConnector(year=year, refresh=refresh, report=update)
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-court-cases failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-lodes")
def load_lodes_command(
    state: str = typer.Option("al", "--state", help="Two-letter state code; one state per run (Alabama trial is ~17 MB)."),
    year: int = typer.Option(2022, "--year", help="LODES year, 2002-2024."),
    all_states: bool = typer.Option(False, "--all", help="Every state and published year (about 20 GB); a rerun resumes."),
) -> None:
    """Download one state's LEHD LODES files and load jobs by 119th-Congress district.

    With --all, exit code 2 means some state-years failed and are listed; a rerun tries them again.
    """
    from .ingestion.lodes import LodesConnector, backfill

    if all_states:
        result = backfill(report=lambda line: typer.echo(line, err=True))
        typer.echo(json.dumps(result, indent=2, sort_keys=True))
        if result["failed"]:
            raise typer.Exit(2)
        return

    try:
        connector = LodesConnector(state=state, year=year)
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-lodes failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-irs-soi-districts")
def load_irs_soi_districts_command(
    year: int = typer.Option(2023, "--year", help="IRS SOI tax year, 2018-2023."),
) -> None:
    """Download the IRS SOI congressional-district CSV (~8 MB) and guide, and load every published cell."""
    from .ingestion.irs_soi import IrsSoiConnector

    try:
        connector = IrsSoiConnector(tax_year=year)
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-irs-soi-districts failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("refresh-sources")
def refresh_sources_command(
    only: list[str] = typer.Option([], "--only", help="Just this step or group of inventory/build.yaml (repeatable)."),
    hours: float = typer.Option(6.0, "--hours", min=0.01, help="Start no new load after this long; the rest waits for the next run."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what is due; load nothing."),
) -> None:
    """Load again every source that is due, most overdue first. Made for a daily timer; safe to run again at any time.

    Only sources already loaded here are refreshed (`build` loads new ones); `refresh-congress` covers Congress.
    Exit code 0: nothing failed. 1: a load failed. 2: loaded with gaps, no room on the disk, or a key is missing.
    """
    from . import build as builder
    from . import refresh_sources as refresh

    try:
        steps = builder.load_manifest()
        wanted = {s.id for s in refresh.refreshable(steps)}
        if unknown := [name for name in only if not any(s.id in wanted and name in (s.id, s.group) for s in steps)]:
            raise typer.BadParameter(f"not a source this command refreshes: {', '.join(unknown)}", param_hint="--only")
        steps = [s for s in steps if not only or s.id in only or s.group in only]
        plan = refresh.read_plan(steps)
        for item in plan.due if dry_run else ():
            when = f"last loaded {item.last:%Y-%m-%d}" if item.last else "new period" if item.waiting else "no record of this period"
            typer.echo(f"due      {item.step.id:<26} {when:<26} research-db {shlex.join(item.command)}")
        typer.echo(f"{len(plan.due)} loads are due; {len(plan.current)} sources are up to date.")
        for step_id in plan.not_loaded:
            typer.echo(f"Not loaded here, so not refreshed: {step_id} (research-db build --only {step_id})")
        for step_id, key in plan.missing_key.items():
            typer.echo(f"Skipped: {step_id} needs {key} in .env (free)")
        if dry_run:
            return
        with refresh.only_one_refresh(typer.echo):
            plan = refresh.read_plan(steps)  # the refresh waited for may have loaded some of it
            result = refresh.run(plan, hours=hours, report=typer.echo)
    except psycopg.OperationalError as exc:
        typer.secho(f"Cannot reach the database: {str(exc).splitlines()[0]}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    headings = {
        "failed": "FAILED, tried again by the next run", "gaps": "Loaded with gaps", "waiting": "Not loaded, perhaps not published yet (read the error)",
        "no_room": "No room", "not_reached": "Not reached in the time allowed, first in line next time",
    }
    typer.echo(f"\nLoaded: {len(result['loaded'])} of {len(plan.due)}.")
    for name, heading in headings.items():
        for line in result[name]:
            typer.echo(f"{heading}: {line}")
    if result["failed"]:
        raise typer.Exit(1)
    if result["gaps"] or result["no_room"] or plan.missing_key:
        raise typer.Exit(2)


@app.command("build")
def build_command(
    profile: str = typer.Option("core", "--profile", help="core (Congress), standard (adds money, maps, economy) or full."),
    only: list[str] = typer.Option([], "--only", help="Load just this step or group and what it needs (repeatable)."),
    list_only: bool = typer.Option(False, "--list", help="Show what would load, its size and missing keys; load nothing."),
    retry: bool = typer.Option(False, "--retry", help="Also repeat loads that finished with gaps."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Do not ask before starting."),
) -> None:
    """Download and load the whole database in the right order; run it again to resume or to update.

    Exit code 0: everything loaded. 2: some steps failed, were skipped or have gaps; they are listed.
    """
    from . import build as builder

    if profile not in builder.PROFILES:
        raise typer.BadParameter(f"choose one of {', '.join(builder.PROFILES)}", param_hint="--profile")
    try:
        steps = builder.select(builder.load_manifest(), profile, only)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--only") from None
    try:
        rows = builder.overview(steps)
    except psycopg.OperationalError as exc:
        typer.secho(f"Cannot reach the database: {str(exc).splitlines()[0]}", err=True, fg=typer.colors.RED)
        typer.echo("Check DATABASE_URL in .env. With Docker, start the database first: docker compose up -d --wait", err=True)
        raise typer.Exit(1) from None
    for row in rows:
        state = "loaded" if not row["left"] else f"{row['left']} of {row['total']} to load" if row["total"] > 1 else "to load"
        notes = [f"about {row['gb']:.1f} GB"] if row["left"] and row["gb"] else []
        if row["missing_key"]:
            notes.append(f"NEEDS {row['missing_key']} in .env")
        elif row["left"] and row["faster_with"]:
            notes.append(f"faster with {row['faster_with']}")
        typer.echo(f"{row['id']:<26} {row['title']:<62} {state:<18} {'; '.join(notes)}")
    needed, free = sum(r["gb"] for r in rows if not r["missing_key"]), builder.free_gb()
    typer.echo(f"\nTo load: about {needed:.0f} GB (rough). Free where downloads are kept: {free:.0f} GB.")
    if list_only:
        typer.echo("\nNot rebuilt by this command yet:")
        for line in builder.not_included():
            typer.echo(f"  - {line}")
        return
    if needed + builder.floor_gb() > free:
        typer.secho(f"Not enough free space: {builder.floor_gb():.0f} GB must stay free (FREE_SPACE_FLOOR_GB in .env). Choose a smaller --profile, use --only, or move DATA_ROOT.", err=True, fg=typer.colors.RED)
        raise typer.Exit(1)
    if not yes and any(r["left"] for r in rows):
        typer.confirm("Start?", abort=True)
    if builder.run_command(("init-db",)) != 0:
        typer.secho("The database is not reachable or could not be set up; check DATABASE_URL in .env.", err=True, fg=typer.colors.RED)
        raise typer.Exit(1)
    outcome = builder.build(steps, report=typer.echo, retry_partial=retry)
    typer.echo(f"\nLoaded: {len(outcome.done)} of {len(steps)} steps.")
    for heading, found in (("Failed (run again to retry)", outcome.failed), ("Loaded with gaps (use --retry)", outcome.partial)):
        for step_id, commands in found.items():
            typer.echo(f"{heading}: {step_id}")
            for line in commands:
                typer.echo(f"    research-db {line}")
    for step_id, reason in outcome.skipped.items():
        typer.echo(f"Skipped: {step_id} ({reason})")
    if outcome.failed or outcome.partial or outcome.skipped:
        raise typer.Exit(2)


def _census_package(label: str, load: Callable[[Callable[[str], None]], dict[str, Any]]) -> None:
    """Run one one-step Census load with a spinner and a plain failure message."""
    apply_migrations()
    try:
        with render_spinner(label) as update:
            result = load(update)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"{label} failed: {exc} (a rerun resumes)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("build-marts")
def build_marts_command(
    select: list[str] = typer.Option([], "--select", help="Only these summary tables (repeatable); default is all."),
) -> None:
    """Build and check the summary tables that reports read. Exit 2: built, but a data check failed."""
    from .marts import build_marts

    try:
        code = build_marts(select)
    except (OSError, RuntimeError) as exc:
        typer.secho(f"build-marts failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    if code:
        raise typer.Exit(code)


@app.command("load-boundaries")
def load_boundaries_command(
    package: str = typer.Option("districts", "--package", help="districts (congressional, state legislative), core (state, county, metro, ZIP area), small-areas (tract, block group, place) or local-areas (towns, school districts, urban, tribal and voting areas)."),
    year: int = typer.Option(2024, "--year", help="Map year: districts 2024; core 2016-2025; small-areas and local-areas 2020."),
) -> None:
    """Download and load one package of Census maps. A rerun resumes."""
    from .ingestion.census_packages import load_boundaries

    _census_package(f"Loading {package} maps for {year}", lambda update: load_boundaries(package, year, update))


@app.command("load-population")
def load_population_command(
    series: list[str] = typer.Option(["2010-2020", "2020-2025"], "--series", help="Estimate series (repeatable)."),
) -> None:
    """Download and load Census population estimates for the nation, states and counties. A rerun resumes."""
    from .ingestion.census_packages import load_population

    for name in series:
        _census_package(f"Loading population {name}", lambda update, name=name: load_population(name, update))


@app.command("load-unemployment")
def load_unemployment_command(
    kind: list[str] = typer.Option([], "--kind", help="Only state, division, county, metro or city (repeatable); default is all, in that order."),
    requests: int = typer.Option(450, "--requests", min=1, max=500, help="Most requests to make now; BLS allows 500 a day."),
) -> None:
    """Load monthly unemployment by state, county, city and metro area (BLS). Needs BLS_API_KEY.

    The whole history takes several days of requests. The command exits with code 2 when the day's requests are used up; run it again the next day.
    """
    from .ingestion.local_unemployment import LocalUnemploymentConnector

    apply_migrations()
    try:
        with render_spinner("Loading unemployment by area") as update:
            connector = LocalUnemploymentConnector(kinds=kind, requests=requests, report=update)
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-unemployment failed: {exc} (a rerun goes on from here)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))
    if not connector.result["finished"]:
        raise typer.Exit(2)


@app.command("load-bls")
def load_bls_command(
    survey: list[str] = typer.Option([], "--survey", help="Only this survey (repeatable), such as cu for consumer prices; the names are in inventory/bls_surveys.yaml. Default is all 66."),
    again: bool = typer.Option(False, "--again", help="Load again from the kept files, also when BLS has not changed them."),
) -> None:
    """Load the Bureau of Labor Statistics' surveys: prices, jobs, wages, productivity, injuries and time use. Needs BLS_CONTACT in .env.

    A rerun fetches only files that BLS has changed. Exits with code 1 when a survey could not be loaded; the others are kept.
    """
    from .ingestion.bls_series import BlsSeriesConnector

    apply_migrations()
    try:
        with render_spinner("Loading BLS surveys") as update:
            connector = BlsSeriesConnector(only=survey, again=again, report=update)
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-bls failed: {exc} (a rerun goes on from here)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))
    if not connector.result["finished"]:
        typer.secho(f"{len(connector.problems)} BLS surveys were not loaded; the reasons are above. Run the command again to retry them.", err=True, fg=typer.colors.RED)
        raise typer.Exit(1)


@app.command("load-treasury")
def load_treasury_command(
    table: list[str] = typer.Option([], "--table", help="Only this table (repeatable); the names are in treasury.published_table. Default is all 186."),
    everything: bool = typer.Option(False, "--everything", help="Fetch every table and year again, also those that have not changed."),
) -> None:
    """Load every table of the Treasury's Fiscal Data: debt, receipts, spending, auctions, interest rates and trust funds. No key needed.

    A rerun fetches only what is missing or has changed. Exits with code 1 when a table could not be loaded; the others are kept.
    """
    from .ingestion.treasury_tables import TreasuryTablesConnector

    apply_migrations()
    try:
        with render_spinner("Loading the Treasury's tables") as update:
            connector = TreasuryTablesConnector(only=table, everything=everything, report=update)
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-treasury failed: {exc} (a rerun goes on from here)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))
    if not connector.result["finished"]:
        typer.secho(f"{len(connector.problems)} Treasury tables were not loaded; the reasons are above. Run the command again to retry them.", err=True, fg=typer.colors.RED)
        raise typer.Exit(1)


@app.command("load-acs")
def load_acs_command(
    year: int = typer.Option(..., "--year", min=2009, help="Release year (last year of the five-year window)."),
    table: list[str] = typer.Option([], "--table", help="Only this table id (repeatable); default is inventory/acs_core_tables.yaml."),
) -> None:
    """Download and load Census survey tables for the nation, states, counties and districts. Needs CENSUS_API_KEY."""
    from .ingestion.acs_tables import AcsTablesConnector

    apply_migrations()
    try:
        with render_spinner(f"Loading ACS {year}") as update:
            connector = AcsTablesConnector(year=year, tables=table or None, report=update)
            run_connector(connector)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-acs failed: {exc} (a rerun starts this year again)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True))


@app.command("load-district-crosswalk")
def load_district_crosswalk_command() -> None:
    """Download and load how districts overlap other areas, and Connecticut's change from counties to regions. A rerun resumes."""
    from .ingestion.census_packages import load_district_crosswalk

    _census_package("Loading the district crosswalk", load_district_crosswalk)


@app.command("load-business-patterns")
def load_business_patterns_command(
    year: int = typer.Option(..., "--year", min=1998, max=2023, help="Reference year (NAICS years, 1998-2023)."),
) -> None:
    """Download and load one year of Census County Business Patterns for states and counties (and the nation from 2008).

    A rerun resumes from the last finished step. Withheld figures load as empty, never as zero.
    """
    from .ingestion.cbp_load import load_year

    apply_migrations()
    try:
        with render_spinner(f"Loading CBP {year}") as update:
            result = load_year(year, update)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        typer.secho(f"load-business-patterns failed: {exc} (a rerun resumes)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("load-cbp-districts")
def load_cbp_districts_command(
    year: int = typer.Option(2023, "--year", help="CBP reference year, 2018-2023."),
) -> None:
    """Download the Census County Business Patterns congressional-district workbook (<1 MB) and load it."""
    from .ingestion.cbp_district import CbpDistrictConnector

    try:
        connector = CbpDistrictConnector(reference_year=year)
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-cbp-districts failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-cvap")
def load_cvap_command(
    release: int = typer.Option(2024, "--release", help="CVAP release (ACS window end year), 2016-2024."),
) -> None:
    """Download the official Census CVAP zip (~59 MB) and load congressional and state-legislative district rows."""
    from .ingestion.cvap import CvapConnector

    try:
        connector = CvapConnector(release=release)
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-cvap failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-courtlistener")
def load_courtlistener_command(
    court: str = typer.Option("scotus", "--court", help="CourtListener court id, e.g. scotus."),
    year: int = typer.Option(2024, "--year", min=1700, max=2100, help="Filing year."),
    limit: int = typer.Option(100, "--limit", min=1, max=500, help="Maximum opinion clusters."),
) -> None:
    """Load published CourtListener opinion clusters (needs COURTLISTENER_API_KEY) as context-only documents."""
    try:
        connector = CourtListenerConnector(court=court, year=year, limit=limit)
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-courtlistener failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-govinfo-hearings")
def load_govinfo_hearings_command(
    year: int = typer.Option(2024, "--year", min=1957, max=2100, help="Hearing publication year (GovInfo lists hearings since 1957)."),
    limit: int = typer.Option(
        25, "--limit", min=1, max=200, help="Maximum hearings to fetch in this bounded run."
    ),
    full_year: bool = typer.Option(
        False, "--full-year", help="Load every hearing GovInfo lists for the year that is not held yet; a stopped run carries on."
    ),
) -> None:
    """Load GovInfo committee hearings (MODS + text) into DATA_ROOT and core.document."""
    connector = GovInfoHearingsConnector(year=year, limit=limit)
    try:
        if full_year:
            typer.echo(json.dumps(backfill_hearings_year(year), indent=2, sort_keys=True, default=str))
            return
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-govinfo-hearings failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-usaspending")
def load_usaspending_command(
    fiscal_year: int = typer.Option(
        2025, "--fiscal-year", min=2008, max=2100, help="U.S. federal fiscal year."
    ),
    limit: int = typer.Option(
        200, "--limit", min=1, max=25_000, help="Maximum awards to fetch in this run."
    ),
) -> None:
    """Load bounded USAspending federal contracts/grants into DATA_ROOT, core.organization (by UEI), and core.document."""
    connector = UsaspendingConnector(fiscal_year=fiscal_year, limit=limit)
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-usaspending failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-senate-lda")
def load_senate_lda_command(
    year: int = typer.Option(2025, "--year", min=1999, max=2100, help="LDA filing year."),
    limit: int = typer.Option(
        100, "--limit", min=1, max=25_000, help="Maximum filings to fetch in this bounded run."
    ),
    full_year: bool = typer.Option(
        False, "--full-year", help="Load every filing of the year (about 30,000-110,000); a rerun resumes."
    ),
) -> None:
    """Download U.S. Senate LDA federal lobbying filings into DATA_ROOT, core.organization, and core.document.

    With --full-year, exit code 2 means loaded, but fewer filings are held than the publisher counts.
    """
    if full_year:
        try:
            result = backfill_lda_year(year, report=lambda line: typer.echo(line, err=True))
        except (OSError, RuntimeError, ValueError, httpx.HTTPError) as exc:
            typer.secho(f"load-senate-lda failed: {exc} (a rerun resumes)", err=True, fg=typer.colors.RED)
            raise typer.Exit(1) from None
        typer.echo(json.dumps(result, indent=2, sort_keys=True))
        if result["missing"] > 0:
            raise typer.Exit(2)
        return
    connector = SenateLdaConnector(year=year, limit=limit)
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-senate-lda failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-house-fd")
def load_house_fd_command(
    year: int = typer.Option(
        2025,
        "--year",
        min=2008,
        max=2100,
        help="Filing year for the House Clerk Financial Disclosure XML index.",
    ),
    limit: int | None = typer.Option(
        None,
        "--limit",
        min=1,
        help="Optional cap on number of filings loaded (for bounded trials).",
    ),
) -> None:
    """Download U.S. House Clerk Financial Disclosure XML index into DATA_ROOT and core.document."""
    connector = HouseFdConnector(year=year, limit=limit)
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-house-fd failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-local-nyc")
def load_local_nyc_command(
    limit: int | None = typer.Option(None, "--limit", min=1, max=50_000, help="Fetch only the newest N bills, to try the loader."),
    offset: int = typer.Option(0, "--offset", min=0, help="Skip this many bills; only with --limit."),
) -> None:
    """Download every New York City Council bill and local law since 1998 (11,622 in 2026-12, about 11 MB)."""
    connector = NycCouncilConnector(limit=limit, offset=offset)
    try:
        run_connector(connector)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.secho(f"load-local-nyc failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(connector.result, indent=2, sort_keys=True, default=str))


@app.command("load-openstates-organizations")
def load_openstates_organizations_command() -> None:
    """Seed canonical federal organizations from the provisioned OpenStates snapshot."""
    with render_spinner("Loading OpenStates federal organization baseline"):
        result = load_openstates_federal_organizations()
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("load-openstates-votes")
def load_openstates_votes_command(
    congress: int = typer.Option(118, min=1, max=LAST_CONGRESS),
    limit: int = typer.Option(
        1, min=1, help="Vote events to load; begin with a smoke batch."
    ),
    resume: bool = typer.Option(
        False, help="Continue from the last committed keyset checkpoint."
    ),
) -> None:
    """Load bounded OpenStates congressional roll calls and member positions."""
    with render_spinner("Loading OpenStates congressional votes"):
        result = load_openstates_votes(congress, limit, resume=resume)
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("plan-openstates-vote-refresh")
def plan_openstates_vote_refresh_command() -> None:
    """Inspect the OpenStates vote source snapshot without mutating any data."""
    with render_spinner("Inspecting OpenStates vote snapshot without writes"):
        result = dry_run_openstates_vote_refresh()
    typer.echo(json.dumps(result, indent=2, sort_keys=True, default=str))


@app.command("validate-openstates-snapshot")
def validate_openstates_snapshot_command(
    manifest: Path = typer.Option(..., exists=True, dir_okay=False, readable=True),
) -> None:
    """Validate one local OpenStates pg_dump without restoring or registering it."""
    try:
        with render_spinner("Validating local OpenStates snapshot without restore"):
            result = validate_snapshot_artifact(manifest)
    except (FileNotFoundError, ValueError, subprocess.CalledProcessError) as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@app.command("create-openstates-snapshot-manifest")
def create_openstates_snapshot_manifest_command(
    artifact: Path = typer.Option(..., exists=True, dir_okay=False, readable=True),
    period: str = typer.Option(..., help="Snapshot period in YYYY-MM format."),
    source_url: str = typer.Option(..., help="Exact immutable provider download URL."),
) -> None:
    """Create a checksum-backed manifest candidate for one downloaded dump."""
    try:
        with render_spinner("Checksumming OpenStates snapshot for manifest"):
            target = write_snapshot_manifest(artifact, period, source_url)
    except (FileNotFoundError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(target)


@app.command("validate-openstates-stage")
def validate_openstates_stage_command(
    database: str = typer.Option(..., help="Isolated provider staging database name."),
) -> None:
    """Validate a restored OpenStates staging database without remapping the FDW."""
    try:
        with render_spinner("Validating restored OpenStates staging database"):
            result = validate_openstates_stage(database)
    except (ValueError, psycopg.Error) as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(json.dumps(result, indent=2, sort_keys=True, default=str))


@app.command("publish-openstates-compatibility-views")
def publish_openstates_compatibility_views_command() -> None:
    """Publish compatibility views after the approved FDW remap."""
    try:
        with render_spinner("Publishing OpenStates compatibility views"):
            publish_openstates_compatibility_views()
    except (FileNotFoundError, ValueError, psycopg.Error) as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo("Published OpenStates compatibility views.")


@app.command("refresh-openstates")
def refresh_openstates_command(
    snapshot_key: str | None = typer.Option(
        None,
        "--snapshot-key",
        help="Kept file the rows come from, such as data-2026-12; the active copy says so itself unless it is older.",
    ),
    month: str | None = typer.Option(
        None,
        "--month",
        help="Month to download and restore, as YYYY-MM; the newest published one if left out.",
    ),
    limit: int | None = typer.Option(
        None,
        "--limit",
        min=1,
        help="Optional cap on number of states to promote in this run.",
    ),
    skip: list[str] = typer.Option(
        None,
        "--skip",
        help="Step name to skip (repeatable: download_dump, restore_copy, activate_copy, drift_check, promote_states, rebuild_marts).",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Print the exact ordered command plan without downloading or mutating data.",
    ),
) -> None:
    """Run or preview the ordered monthly OpenStates refresh pipeline (Phase 6B)."""
    try:
        report = run_refresh_openstates(
            snapshot_key=snapshot_key,
            month=month,
            limit=limit,
            skip=skip or (),
            dry_run=dry_run,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(json.dumps(report, indent=2, sort_keys=True))
    if report["status"] == "failed":
        raise typer.Exit(1)
    if report["status"] == "partial":
        raise typer.Exit(2)


@app.command("restore-openstates")
def restore_openstates_command(
    month: str | None = typer.Option(None, "--month", help="Month of a kept file, as YYYY-MM; the newest one if left out."),
) -> None:
    """Restore a downloaded OpenStates month into a database of its own and compare it with the active copy."""
    try:
        with render_spinner("Restoring and comparing the OpenStates copy"):
            report = restore_snapshot(f"data-{month}" if month else None)
    except (SnapshotRejected, FileNotFoundError) as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(json.dumps(report, indent=2, sort_keys=True))
    if report.get("problems"):
        raise typer.Exit(1)


@app.command("activate-openstates")
def activate_openstates_command(
    candidate: str | None = typer.Option(None, "--copy", help="Name of a restored copy; the newest finished one if left out."),
) -> None:
    """Make a restored and compared OpenStates copy the active one; the previous copy is kept under another name."""
    try:
        report = activate_snapshot(candidate)
    except (SnapshotRejected, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from None
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@app.command("load-openstates-people-records")
def load_openstates_people_records_command(
    again: bool = typer.Option(False, "--again", help="Read months that are loaded already too."),
) -> None:
    """Load offices and committee seats with their dates, names, pages and contact offices of state and local officials."""
    from .ingestion.openstates_records import load_people_records

    typer.echo(json.dumps(load_people_records(again=again), indent=2, sort_keys=True))


@app.command("relink-openstates-people-records")
def relink_openstates_people_records_command() -> None:
    """Point OpenStates people records at our people again after people were added or merged, by identifier only."""
    from .ingestion.openstates_records import relink_people_records

    typer.echo(json.dumps(relink_people_records(), indent=2, sort_keys=True))


@app.command("load-openstates-vote-records")
def load_openstates_vote_records_command(
    again: bool = typer.Option(False, "--again", help="Read months that are loaded already too."),
) -> None:
    """Load every state vote as published, also where only the voter's name is printed, with notes, totals and sources."""
    from .ingestion.openstates_kept import load_kept_tables

    typer.echo(json.dumps(load_kept_tables("votes", again=again), indent=2, sort_keys=True))


@app.command("load-openstates-register")
def load_openstates_register_command(
    again: bool = typer.Option(False, "--again", help="Read months that are loaded already too."),
) -> None:
    """Load legislatures and councils, districts, chambers and committees, seats and people with every published field, from every kept month."""
    from .ingestion.openstates_kept import load_kept_tables

    typer.echo(json.dumps(load_kept_tables("register", again=again), indent=2, sort_keys=True))


@app.command("load-openstates-bill-records")
def load_openstates_bill_records_command(
    again: bool = typer.Option(False, "--again", help="Read months that are loaded already too."),
) -> None:
    """Load state bills with every published field, their steps, sponsors and papers in every kept month, and join them with our bills."""
    from .ingestion.openstates_kept import load_kept_tables

    typer.echo(json.dumps(load_kept_tables("bill-records", again=again), indent=2, sort_keys=True))


@app.command("load-openstates-bill-details")
def load_openstates_bill_details_command(
    again: bool = typer.Option(False, "--again", help="Read months that are loaded already too."),
) -> None:
    """Load abstracts, other titles and numbers, sources, versions with their web copies, and related bills of state bills."""
    from .ingestion.openstates_kept import load_kept_tables

    typer.echo(json.dumps(load_kept_tables("bills", again=again), indent=2, sort_keys=True))


@app.command("load-openstates-bill-texts")
def load_openstates_bill_texts_command(
    again: bool = typer.Option(False, "--again", help="Read months that are loaded already too."),
) -> None:
    """Load the wording of state bills, one version per bill, from every kept month."""
    from .ingestion.openstates_kept import load_kept_tables

    typer.echo(json.dumps(load_kept_tables("bill-texts", again=again), indent=2, sort_keys=True))


@app.command("load-openstates-events")
def load_openstates_events_command(
    again: bool = typer.Option(False, "--again", help="Read months that are loaded already too."),
) -> None:
    """Load hearings and other events of state legislatures: agendas with their bills, participants, papers, recordings and places."""
    from .ingestion.openstates_kept import load_kept_tables

    typer.echo(json.dumps(load_kept_tables("events", again=again), indent=2, sort_keys=True))


@app.command("promote-openstates")
def promote_openstates_command(
    jurisdiction: list[str] = typer.Option(
        None,
        "--jurisdiction",
        help="OCD jurisdiction id (repeatable, e.g. ocd-jurisdiction/country:us/state:de/government).",
    ),
    all_states: bool = typer.Option(
        False,
        "--all-states",
        help="Promote all non-federal jurisdictions in openstates_source ordered smallest-first.",
    ),
    limit: int | None = typer.Option(
        None,
        "--limit",
        min=1,
        help="Maximum number of jurisdictions to promote in this run.",
    ),
    skip_existing: bool = typer.Option(
        False,
        "--skip-existing",
        help="Skip jurisdictions already present in core.jurisdiction.",
    ),
    auxiliary_only: bool = typer.Option(
        False,
        "--auxiliary-only",
        help="Fast nationwide backfill of division, post, and bill_document for already-promoted states.",
    ),
    older_copies_only: bool = typer.Option(
        False,
        "--older-copies-only",
        help="Load nothing: remove the actions, sponsors and paper links that earlier monthly files left beside those of the newest.",
    ),
    snapshot_key: str | None = typer.Option(
        None,
        "--snapshot-key",
        help="Kept file the rows come from, such as data-2026-12; the active copy says so itself unless it is older.",
    ),
) -> None:
    """Promote one or more state jurisdictions from read-only openstates_source FDW into core/fact."""
    try:
        if older_copies_only:
            report = drop_older_openstates_months(snapshot_key=snapshot_key, jurisdictions=jurisdiction or None)
            if report["left_alone"]:
                typer.echo(json.dumps(report, indent=2, sort_keys=True))
                raise ValueError(f"{len(report['left_alone'])} states were left as they are; load them with --jurisdiction and run this again")
            conflicts = 0
        elif auxiliary_only:
            report = backfill_openstates_auxiliary_tables(snapshot_key=snapshot_key)
            conflicts = 0
        elif all_states or (jurisdiction and len(jurisdiction) > 1) or limit is not None or skip_existing:
            report = promote_openstates_batch(
                jurisdiction or None,
                all_states=all_states,
                snapshot_key=snapshot_key,
                limit=limit,
                skip_existing=skip_existing,
            )
            conflicts = report.get("total_person_conflicts", 0)
        elif jurisdiction:
            report = promote_openstates_jurisdiction(jurisdiction[0], snapshot_key=snapshot_key)
            conflicts = report.get("person_conflicts", 0)
        else:
            raise ValueError("pass --jurisdiction <ocd_id> or --all-states")
    except (RuntimeError, ValueError) as exc:
        typer.secho(f"promote-openstates failed: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.echo(json.dumps(report, indent=2, sort_keys=True))
    if conflicts:
        raise typer.Exit(2)


@app.command("congress-health")
def congress_health_command() -> None:
    """Write one read-only source-aware congressional ingestion health report."""
    typer.echo(
        json.dumps(congressional_health(), indent=2, sort_keys=True, default=str)
    )


@app.command("census-health")
def census_health_command() -> None:
    """Write one read-only health report for Census bulk packages and lineage."""
    result = census_health()
    typer.echo(json.dumps(result, indent=2, sort_keys=True, default=str))
    if result["status"] == "failed":
        raise typer.Exit(1)


@app.command("report-congressional-identity-exceptions")
def report_congressional_identity_exceptions_command() -> None:
    """Write current unresolved sponsor and voter identifiers without matching names."""
    with render_spinner("Reporting unresolved congressional identities"):
        result = unresolved_congressional_identities()
    typer.echo(json.dumps(result, indent=2, sort_keys=True, default=str))


@app.command("recover-stale-congress-runs")
def recover_stale_congress_runs_command(
    older_than: str = typer.Option("6 hours", help="PostgreSQL interval threshold."),
) -> None:
    """Mark abandoned congressional runs failed with an explicit recovery reason."""
    typer.echo(
        json.dumps(recover_stale_congressional_runs(older_than), indent=2, default=str)
    )


@catalog_app.command("browse", hidden=True)
def catalog_browse(
    basket: str = typer.Option("default", help="Persistent selection name."),
) -> None:
    """Open the source-first browser; current ACS metadata is prepared automatically."""
    _catalog_ready()
    launch_browser(None, basket)


@catalog_app.command("basket", hidden=True)
def catalog_basket_view(name: str = typer.Argument("default")) -> None:
    """Show one persistent selection basket."""
    typer.echo(json.dumps(catalog_basket(name), indent=2, sort_keys=True, default=str))


@catalog_app.command("draft", hidden=True)
def catalog_draft_view(name: str = typer.Argument("default")) -> None:
    """Write a disabled review-only draft from a basket."""
    typer.echo(catalog_draft(name))


@app.command("plan-list", hidden=True)
def plan_list() -> None:
    """List the small, version-controlled ingestion contracts."""
    for plan in load_plans():
        typer.echo(
            f"{plan['id']}\t{plan['cadence']}\t{plan['dataset']}\t{plan['handler']}"
        )


@app.command("plan-run", hidden=True)
def plan_run(
    plan_id: str = typer.Argument(..., help="One-word plan ID from plan-list."),
) -> None:
    """Execute one declared ingestion contract and retain its normal lineage."""
    typer.echo(f"Ingested {run_plan(plan_id)} records from {plan_id}.")


@app.command("plan-due", hidden=True)
def plan_due(
    dry_run: bool = typer.Option(
        False, help="Show due plans without contacting providers."
    ),
) -> None:
    """Run every contract due for refresh; intended for cron or a systemd timer."""
    plans = due_plans()
    if dry_run:
        for plan in plans:
            typer.echo(plan["id"])
        return
    # One plan's failure must not prevent the rest of the due batch from
    # running -- a systemd timer invoking this daily should not have every
    # later plan silently skipped because an earlier one hit a transient
    # provider error.
    failed_plans: list[str] = []
    for plan in plans:
        try:
            typer.echo(f"{plan['id']}: {run_plan(plan['id'])} records")
        except Exception as exc:  # noqa: BLE001 -- one bad plan must not abort the batch
            failed_plans.append(plan["id"])
            typer.echo(f"{plan['id']}: FAILED ({exc})")
    if failed_plans:
        raise typer.Exit(1)


@ingest_app.command("census-acs")
def census_acs(
    year: int = typer.Option(...),
    state: str = typer.Option(..., help="Two-digit state FIPS code."),
    variables: str = typer.Option(..., help="Comma-separated Census variable IDs."),
    dataset: str = typer.Option("acs/acs5"),
) -> None:
    count = ingest_acs(year, state, variables.split(","), dataset)
    typer.echo(f"Ingested {count} ACS measurements.")


@ingest_app.command("census-plan")
def census_plan(
    contract: str = typer.Option(
        ..., help="One-word Census contract ID, e.g. acshome."
    ),
) -> None:
    """Discover selected Census metadata only; no observations are downloaded."""
    typer.echo(json.dumps(plan_contract(contract), indent=2, sort_keys=True))


@ingest_app.command("census-discover")
def census_discover(
    year: int = typer.Option(
        ...,
        min=2005,
        help="ACS release year whose official table list should be cataloged.",
    ),
) -> None:
    """Catalog ACS table metadata and housing candidates; no ACS data is fetched."""
    typer.echo(json.dumps(discover_acs_tables(year), indent=2, sort_keys=True))


@ingest_app.command("census-field-catalog")
def census_field_catalog(
    year: int = typer.Option(
        ..., min=2021, help="ACS table-based release year to document."
    ),
) -> None:
    """Populate catalog.dataset_field with every table's field labels; no ACS data is fetched."""
    typer.echo(f"Registered {load_acs_field_catalog(year)} dataset_field rows.")


@ingest_app.command("census-review")
def census_review(
    contract: str = typer.Option(
        ..., help="Draft ACS bulk contract ID, e.g. acshousing."
    ),
) -> None:
    """Show the exact table IDs selected by a disabled ACS bulk contract."""
    typer.echo(json.dumps(review_bulk_contract(contract), indent=2, sort_keys=True))


@ingest_app.command("acs-bulk-plan")
def acs_bulk_plan(
    basket: str = typer.Option(
        "default", help="Catalog selection containing 2022+ ACS 5-year Detailed Tables."
    ),
) -> None:
    """Write a disabled ACS table-based bulk plan from a browser selection."""
    path = write_acs5_bulk_plan(basket, catalog_basket(basket))
    typer.echo(path)


@ingest_app.command("acs-bulk-preview")
def acs_bulk_preview(
    plan: Path = typer.Option(
        ...,
        exists=True,
        dir_okay=False,
        help="Draft plan produced by the browser or acs-bulk-plan.",
    ),
) -> None:
    """Measure every planned ACS artifact; never download its contents."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Measuring ACS bulk artifacts", len(payload.get("artifacts", []))
    ) as update:
        report = preview_acs5_bulk_plan(plan, update)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@ingest_app.command("acs-bulk-approve")
def acs_bulk_approve(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    geography: list[str] = typer.Option(
        ..., help="Canonical geography types to load; repeat this option."
    ),
) -> None:
    """Approve a previewed ACS plan with an explicit canonical geography scope."""
    typer.echo(
        json.dumps(
            approve_plan(plan, {"geography_types": geography}), indent=2, sort_keys=True
        )
    )


@ingest_app.command("acs-bulk-download")
def acs_bulk_download(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    workers: int = typer.Option(
        1,
        min=1,
        help="Concurrent downloads (thread pool; each artifact is a separate file).",
    ),
) -> None:
    """Resumably download an approved ACS plan and register immutable artifacts."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Downloading ACS bulk artifacts", len(payload.get("artifacts", []))
    ) as update:
        result = download_plan(plan, update, workers=workers)
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@ingest_app.command("cbp-bulk-plan")
def cbp_bulk_plan(
    basket: str = typer.Option(
        "default", help="Catalog selection containing one CBP complete bundle."
    ),
) -> None:
    """Write a disabled County Business Patterns bulk plan from a browser selection."""
    typer.echo(write_cbp_bulk_plan(basket, catalog_basket(basket)))


@ingest_app.command("cbp-bulk-preview")
def cbp_bulk_preview(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Measure every planned CBP artifact; never download its contents."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Measuring CBP bulk artifacts", len(payload.get("artifacts", []))
    ) as update:
        report = preview_cbp_bulk_plan(plan, update)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@ingest_app.command("cbp-bulk-approve")
def cbp_bulk_approve(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    geography: list[str] = typer.Option(
        ..., help="Canonical geography levels to load; repeat this option."
    ),
    naics_prefix: list[str] = typer.Option(
        [], help="Optional NAICS prefixes to retain; repeat this option."
    ),
) -> None:
    """Approve a previewed CBP plan with explicit geography and industry scope."""
    scope = {"geography_levels": geography, "naics_prefixes": naics_prefix or ["all"]}
    typer.echo(json.dumps(approve_plan(plan, scope), indent=2, sort_keys=True))


@ingest_app.command("cbp-bulk-download")
def cbp_bulk_download(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Resumably download an approved CBP plan and register immutable artifacts."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Downloading CBP bulk artifacts", len(payload.get("artifacts", []))
    ) as update:
        result = download_plan(plan, update)
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@ingest_app.command("cbp-bulk-stage")
def cbp_bulk_stage(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Stage approved, downloaded CBP source rows without altering facts."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Staging CBP source rows") as update:
        count = stage_cbp(payload, update)
    advance_plan(plan, "downloaded", "staged", "staging", {"row_count": count})
    typer.echo(f"Staged {count} CBP source rows.")


@ingest_app.command("cbp-bulk-load")
def cbp_bulk_load(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Load staged CBP rows into artifact-linked canonical business facts."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Loading CBP business facts") as update:
        count = load_cbp(payload, update)
    advance_plan(plan, "staged", "loaded", "load", {"fact_count": count})
    typer.echo(f"Loaded {count} CBP business facts.")


@ingest_app.command("fec-bulk-preview", hidden=True)
def fec_bulk_preview_command(
    family: str = typer.Option(..., help="indiv, oth, pas2, or oppexp."),
) -> None:
    """Run the capacity gate against one FEC bulk family's local legacy archives."""
    typer.echo(
        json.dumps(preview_family(family), indent=2, sort_keys=True, default=str)
    )


@ingest_app.command("fec-bulk-register", hidden=True)
def fec_bulk_register_command(
    family: str = typer.Option(..., help="indiv, oth, pas2, or oppexp."),
) -> None:
    """Checksum and register every local cycle archive for one FEC bulk family."""
    with render_spinner(f"Registering FEC {family} archives") as update:
        keys = register_family(family, update=update)
    typer.echo(f"Registered {len(keys)} FEC {family} artifacts: {', '.join(keys)}")


@ingest_app.command("fec-bulk-stage", hidden=True)
def fec_bulk_stage_command(
    family: str = typer.Option(..., help="indiv, oth, pas2, or oppexp."),
) -> None:
    """Stage every registered FEC bulk archive for one family into stage.fec_row."""
    apply_migrations()
    with render_spinner(f"Staging FEC {family} rows") as update:
        count = stage_family(family, update)
    typer.echo(f"Staged {count} FEC {family} rows.")


@ingest_app.command("pep-bulk-plan")
def pep_bulk_plan(
    basket: str = typer.Option(
        "default", help="Catalog selection containing one PEP release vintage."
    ),
) -> None:
    """Write a disabled Population Estimates Program vintage plan."""
    typer.echo(write_pep_bulk_plan(basket, catalog_basket(basket)))


@ingest_app.command("pep-bulk-preview")
def pep_bulk_preview(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Measure every planned PEP artifact; never download its contents."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Measuring PEP bulk artifacts", len(payload.get("artifacts", []))
    ) as update:
        report = preview_pep_bulk_plan(plan, update)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@ingest_app.command("pep-bulk-approve")
def pep_bulk_approve(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    geography: list[str] = typer.Option(
        ..., help="Canonical geography levels to load; repeat this option."
    ),
) -> None:
    """Approve a previewed PEP vintage with an explicit geography scope."""
    typer.echo(
        json.dumps(
            approve_plan(plan, {"geography_levels": geography}),
            indent=2,
            sort_keys=True,
        )
    )


@ingest_app.command("pep-bulk-download")
def pep_bulk_download(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Resumably download an approved PEP plan and register immutable artifacts."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Downloading PEP bulk artifacts", len(payload.get("artifacts", []))
    ) as update:
        result = download_plan(plan, update)
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@ingest_app.command("pep-bulk-stage")
def pep_bulk_stage(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Stage approved PEP source rows without altering canonical estimates."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Staging PEP source rows") as update:
        count = stage_pep(payload, update)
    advance_plan(plan, "downloaded", "staged", "staging", {"row_count": count})
    typer.echo(f"Staged {count} PEP source rows.")


@ingest_app.command("pep-bulk-load")
def pep_bulk_load(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Load staged PEP rows into artifact-linked canonical population estimates."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Loading PEP population estimates") as update:
        count = load_pep(payload, update)
    advance_plan(plan, "staged", "loaded", "load", {"fact_count": count})
    typer.echo(f"Loaded {count} PEP population estimates.")


@ingest_app.command("dhc-bulk-plan")
def dhc_bulk_plan(
    basket: str = typer.Option(
        "default", help="Catalog selection containing the complete 2020 DHC archive."
    ),
) -> None:
    """Write a disabled 2020 Decennial DHC archive plan."""
    typer.echo(write_dhc_bulk_plan(basket, catalog_basket(basket)))


@ingest_app.command("dhc-bulk-preview")
def dhc_bulk_preview(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Measure the DHC archive; never download its contents."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Measuring DHC bulk archive", len(payload.get("artifacts", []))
    ) as update:
        report = preview_dhc_bulk_plan(plan, update)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@ingest_app.command("dhc-bulk-approve")
def dhc_bulk_approve(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    summary_level: list[str] = typer.Option(
        ..., help="DHC summary levels to load; repeat."
    ),
    table: list[str] = typer.Option(..., help="DHC table IDs to load; repeat."),
) -> None:
    """Approve DHC summary levels and tables before downloading the archive."""
    typer.echo(
        json.dumps(
            approve_plan(plan, {"summary_levels": summary_level, "tables": table}),
            indent=2,
            sort_keys=True,
        )
    )


@ingest_app.command("dhc-bulk-download")
def dhc_bulk_download(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Resumably download approved DHC artifacts and register checksums."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Downloading DHC bulk artifacts", len(payload.get("artifacts", []))
    ) as update:
        typer.echo(json.dumps(download_plan(plan, update), indent=2, sort_keys=True))


@ingest_app.command("dhc-bulk-stage")
def dhc_bulk_stage(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Stage selected DHC GEO records without changing canonical facts."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Staging DHC GEO records") as update:
        count = stage_dhc(payload, update)
    advance_plan(plan, "downloaded", "staged", "staging", {"geo_row_count": count})
    typer.echo(f"Staged {count} DHC GEO records.")


@ingest_app.command("dhc-bulk-load")
def dhc_bulk_load(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Load approved DHC table cells with GEO/LOGRECNO and artifact lineage."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Loading DHC table values") as update:
        count = load_dhc(payload, update)
    advance_plan(plan, "staged", "loaded", "load", {"value_count": count})
    typer.echo(f"Loaded {count} DHC table values.")


@ingest_app.command("tiger-bulk-plan")
def tiger_bulk_plan(
    basket: str = typer.Option(
        "default",
        help="Catalog selection containing one reviewed TIGER boundary package.",
    ),
) -> None:
    """Write a disabled TIGER/Line boundary plan from one reviewed package."""
    typer.echo(write_tiger_bulk_plan(basket, catalog_basket(basket)))


@ingest_app.command("tiger-bulk-preview")
def tiger_bulk_preview(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Measure TIGER archive sizes; never download their contents."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Measuring TIGER bulk archives", len(payload.get("artifacts", []))
    ) as update:
        report = preview_tiger_bulk_plan(plan, update)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@ingest_app.command("tiger-bulk-approve")
def tiger_bulk_approve(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    layer: list[str] = typer.Option(
        ..., help="Boundary layers to load; repeat this option."
    ),
) -> None:
    """Approve named TIGER layers for one boundary vintage."""
    typer.echo(
        json.dumps(approve_plan(plan, {"layers": layer}), indent=2, sort_keys=True)
    )


@ingest_app.command("tiger-bulk-download")
def tiger_bulk_download(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    workers: int = typer.Option(
        4,
        min=1,
        max=16,
        help="Concurrent artifact downloads; each member remains independently resumable.",
    ),
) -> None:
    """Resumably download approved TIGER artifacts and register checksums."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Downloading TIGER bulk archives", len(payload.get("artifacts", []))
    ) as update:
        result = download_plan(plan, update, workers=workers)
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@ingest_app.command("tiger-bulk-stage")
def tiger_bulk_stage(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Stage approved TIGER features without changing canonical boundaries."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Staging TIGER source features") as update:
        count = stage_tiger(payload, update)
    advance_plan(plan, "downloaded", "staged", "staging", {"feature_count": count})
    typer.echo(f"Staged {count} TIGER source features.")


@ingest_app.command("tiger-bulk-load")
def tiger_bulk_load(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
) -> None:
    """Load staged TIGER features into artifact-linked PostGIS boundaries."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Loading TIGER geography boundaries") as update:
        count = load_tiger(payload, update)
    advance_plan(plan, "staged", "loaded", "load", {"boundary_count": count})
    typer.echo(f"Loaded {count} TIGER geography boundaries.")


@ingest_app.command("crosswalk-plan")
def crosswalk_plan(
    dataset: str = typer.Option(
        ...,
        help="census.redistricting_relationship or census.redistricting_bef.",
    ),
) -> None:
    """Write a review-only plan for Census district relationship files or block equivalency files."""
    typer.echo(write_crosswalk_plan(dataset))


@ingest_app.command("crosswalk-preview")
def crosswalk_preview(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Measure the crosswalk download and database growth without downloading anything."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Measuring Census crosswalk files", len(payload.get("artifacts", []))
    ) as update:
        report = preview_crosswalk_plan(plan, update)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))


@ingest_app.command("crosswalk-approve")
def crosswalk_approve(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Approve a previewed crosswalk plan for download."""
    typer.echo(
        json.dumps(approve_plan(plan, {"families": list(FAMILIES)}), indent=2, sort_keys=True)
    )


@ingest_app.command("crosswalk-download")
def crosswalk_download(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    workers: int = typer.Option(2, min=1, max=8, help="Concurrent downloads."),
) -> None:
    """Resumably download approved crosswalk files and register their checksums."""
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_progress(
        "Downloading Census crosswalk files", len(payload.get("artifacts", []))
    ) as update:
        result = download_plan(plan, update, workers=workers)
    typer.echo(json.dumps(result, indent=2, sort_keys=True))


@ingest_app.command("crosswalk-stage")
def crosswalk_stage(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Stage downloaded crosswalk files without changing canonical tables."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Staging Census crosswalk rows") as update:
        counts = stage_crosswalk(payload, update)
    if payload.get("state") == "downloaded":
        advance_plan(plan, "downloaded", "staged", "staging", {"row_count": sum(counts.values())})
    typer.echo(json.dumps(counts, indent=2, sort_keys=True))


@ingest_app.command("crosswalk-load")
def crosswalk_load(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Promote staged rows into core.geography_crosswalk."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Loading Census crosswalk") as update:
        results = load_crosswalk(payload, update)
    if payload.get("state") == "staged":
        advance_plan(plan, "staged", "loaded", "load", {"stored": sum(r["stored"] for r in results.values())})
    typer.echo(json.dumps(results, indent=2, sort_keys=True))


@ingest_app.command("crosswalk-validate")
def crosswalk_validate(plan: Path = typer.Option(..., exists=True, dir_okay=False)) -> None:
    """Check staged and stored crosswalk rows against each other."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    report = validate_crosswalk(payload)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))
    if not report["ok"]:
        raise typer.Exit(1)


@ingest_app.command("link-divisions")
def link_divisions() -> None:
    """Link divisions to the CD119 and 2024 state legislative boundaries by identifier."""
    apply_migrations()
    report = link_division_boundaries()
    typer.echo(
        json.dumps(
            {
                "seeded_divisions": report.seeded_divisions,
                "new_links": report.new_links,
                "crosswalk_links": report.crosswalk_links,
                "retired_divisions": report.retired_divisions,
                "families": report.families,
                "unlinked_by_reason": report.unlinked_by_reason(),
            },
            indent=2,
            sort_keys=True,
            default=str,
        )
    )


@ingest_app.command("tiger-bulk-validate")
def tiger_bulk_validate(
    plan: Path = typer.Option(..., exists=True, dir_okay=False),
    rerun_load: bool = typer.Option(
        False,
        "--rerun-load",
        help=(
            "Replay only the canonical TIGER promotion and prove its "
            "count/validity fingerprint is unchanged."
        ),
    ),
) -> None:
    """Validate retained TIGER evidence and source/stage/publish reconciliation."""
    apply_migrations()
    payload = yaml.safe_load(plan.read_text()) or {}
    with render_spinner("Validating TIGER source and canonical evidence"):
        report = validate_tiger_plan(payload, rerun_load=rerun_load)
    typer.echo(json.dumps(report, indent=2, sort_keys=True))
    if not report["passed"]:
        raise typer.Exit(code=1)


@ingest_app.command("census-search")
def census_search(
    text: str = typer.Option(
        ..., help="Words to find in the ID, title, universe, or product type."
    ),
    year: int = typer.Option(2024, min=2005),
    product: str | None = typer.Option(
        None, help="Optional product filter, e.g. detailed or profile."
    ),
    limit: int = typer.Option(50, min=1, max=500),
) -> None:
    """Search the local ACS table catalog without contacting Census."""
    typer.echo(
        json.dumps(
            search_acs_tables(year, text, product, limit), indent=2, sort_keys=True
        )
    )


@ingest_app.command("census-table")
def census_table(
    table_id: str = typer.Option(..., "--id", help="ACS table ID, e.g. B25003."),
    year: int = typer.Option(2024, min=2005),
    all_fields: bool = typer.Option(
        False,
        "--all",
        help="Include Census annotation fields in addition to estimates and MOEs.",
    ),
) -> None:
    """Show official field-level metadata for one Detailed, Profile, or Subject table."""
    typer.echo(
        json.dumps(
            describe_acs_table(year, table_id, include_annotations=all_fields),
            indent=2,
            sort_keys=True,
        )
    )


@ingest_app.command("fred")
def fred(series_id: str = typer.Option(...)) -> None:
    typer.echo(f"Ingested {ingest_series(series_id)} FRED observations.")


@ingest_app.command("bls")
def bls(
    dataset_id: str = typer.Option(..., help="e.g. bls.cpi or bls.laus"),
    series_id: str = typer.Option(...),
) -> None:
    typer.echo(f"Ingested {ingest_bls_series(dataset_id, series_id)} BLS observations.")


@ingest_app.command("congress-bill")
def congress_bill(
    congress: int = typer.Option(...),
    bill_type: str = typer.Option(...),
    bill_number: int = typer.Option(...),
) -> None:
    typer.echo(
        f"Ingested {ingest_bill(congress, bill_type, bill_number)} bill record(s)."
    )


@bootstrap_app.command("congress-bills")
def congress_bills(
    congress: int = typer.Option(..., min=1),
    max_records: int = typer.Option(
        250,
        min=1,
        help="Maximum bills to retrieve; use repeated runs for controlled backfills.",
    ),
    offset: int = typer.Option(
        0,
        min=0,
        help="Zero-based Congress.gov page offset; advance this for historical backfills.",
    ),
) -> None:
    """Ingest a bounded page sequence of Congress.gov bill metadata."""
    from .ingestion.congress import ingest_bills

    typer.echo(
        f"Ingested {ingest_bills(congress, max_records, offset=offset, mode='backfill')} bill records."
    )


@bootstrap_app.command("register")
def register(
    dataset: str = typer.Option(
        ..., help="Existing catalog dataset ID, e.g. congress.legislation."
    ),
    path: Path = typer.Option(
        ..., exists=True, file_okay=True, dir_okay=False, readable=True
    ),
    key: str = typer.Option(
        ..., help="Stable source-scoped artifact key; never reuse for a different file."
    ),
    origin: str | None = typer.Option(
        None, help="Original publisher URL, or omit to retain the file URI."
    ),
    note: str | None = typer.Option(
        None, help="Short provenance note; does not assert authenticity."
    ),
) -> None:
    """Checksum and register one existing local artifact without copying or parsing it."""
    resolved = path.resolve()
    spec = ArtifactSpec(
        dataset_id=dataset,
        artifact_key=key,
        url=origin or resolved.as_uri(),
        filename=resolved.name,
        metadata={"admission": "local", "note": note}
        if note
        else {"admission": "local"},
    )
    typer.echo(register_local(spec, resolved))


@bootstrap_app.command("treasury-curve")
def treasury_curve(
    year: int = typer.Option(..., min=1990),
    curve_type: str = typer.Option("daily_treasury_yield_curve"),
) -> None:
    """Ingest every published tenor in a Treasury curve for one calendar year."""
    typer.echo(
        f"Ingested {ingest_yield_curve(year, curve_type)} Treasury curve measurements."
    )


@bootstrap_app.command("fred-core")
def fred_core(
    category: str | None = typer.Option(
        None, help="One manifest category, e.g. inflation or commodities."
    ),
    max_priority: int = typer.Option(1, min=1, max=3),
) -> None:
    """Backfill curated FRED macro, rate, market, commodity, and FX series."""
    with render_spinner("Backfilling curated FRED series") as update:
        successes, failures = ingest_manifest(
            category=category, priority=max_priority, report=update
        )
    typer.echo(
        f"Ingested {len(successes)} FRED series and {sum(successes.values())} observations."
    )
    if failures:
        typer.echo(f"{len(failures)} series failed: {', '.join(failures)}")
        raise typer.Exit(1)


@bootstrap_app.command("bls-core")
def bls_core(
    category: str | None = typer.Option(
        None, help="One manifest category, e.g. inflation or labor."
    ),
    max_priority: int = typer.Option(1, min=1, max=3),
) -> None:
    """Backfill curated BLS CPI and LAUS series."""
    with render_spinner("Backfilling curated BLS series") as update:
        successes, failures = ingest_bls_manifest(
            category=category, priority=max_priority, report=update
        )
    typer.echo(
        f"Ingested {len(successes)} BLS series and {sum(successes.values())} observations."
    )
    if failures:
        typer.echo(f"{len(failures)} series failed: {', '.join(failures)}")
        raise typer.Exit(1)


@bootstrap_app.command("acs-housing")
def acs_housing(
    year: int = typer.Option(..., min=2009),
    states: str = typer.Option(
        "", help="Comma-separated state FIPS codes; omit only with --nationwide."
    ),
    nationwide: bool = typer.Option(
        False, help="Load all state/territory counties; this is a large job."
    ),
) -> None:
    """Bootstrap the curated ACS 5-year county housing table groups."""
    if nationwide:
        selected = list(STATE_FIPS)
    elif states:
        selected = [state.strip() for state in states.split(",") if state.strip()]
    else:
        raise typer.BadParameter(
            "Pass --states 24,51 or explicitly choose --nationwide"
        )
    typer.echo(
        f"Ingested {bootstrap_housing(year, selected)} ACS housing measurements."
    )


@bootstrap_app.command("openstates-dump")
def openstates_dump(
    year: int | None = typer.Option(None, min=2010),
    month: int | None = typer.Option(None, min=1, max=12),
    schema: bool = typer.Option(
        True, help="Also download the matching schema archive."
    ),
    data: bool = typer.Option(
        False, help="Download the large public data archive as well."
    ),
    refresh: bool = typer.Option(
        True,
        help="Ask the publisher whether this month's file changed, and download it again when it did.",
    ),
) -> None:
    """Download and checksum the official OpenStates dump; do not restore it.

    The address is ``https://data.openstates.org/postgres/monthly/YYYY-MM-public.pgdump``.
    Omit the year and month to try this month, then last month if this month is
    not published yet. A later run of the same month keeps the old file when
    the publisher has replaced the bytes.
    """
    if not schema and not data:
        raise typer.BadParameter("Choose at least one of --schema or --data")
    if not refresh and (year is None or month is None):
        raise typer.BadParameter("Pass --year and --month when --no-refresh is set")
    try:
        if year is None or month is None:
            year, month = resolve_published_month(year, month)
        with render_spinner(
            f"Downloading approved OpenStates {year}-{month:02d} dump artifacts"
        ):
            paths = download_monthly_dump(
                year, month, include_schema=schema, include_data=data, refresh=refresh
            )
    except (ValueError, SnapshotNotPublished, SnapshotCapacityError) as exc:
        raise typer.BadParameter(str(exc)) from None
    for path in paths:
        typer.echo(path)


def _print_table(rows: list[dict[str, Any]]) -> None:
    """Rows as comma-separated values on standard output."""
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]) if rows else [], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def _number(value: float | None) -> str:
    return "" if value is None else format(value, ",").removesuffix(".0")


@app.command("series")
def series_command(
    text: str = typer.Argument(..., help="Words to search for, such as 'federal funds rate', or a series id from that search."),
    start: datetime | None = typer.Option(None, formats=["%Y-%m-%d"], help="First date."),
    limit: int | None = typer.Option(None, min=1, help="Most series or values to show. Default 25; with --csv, all values of a series."),
    as_csv: bool = typer.Option(False, "--csv", help="Print comma-separated values."),
) -> None:
    """Find a national economic series, or print the values of one."""
    from .web import queries, series

    more = False
    try:
        with queries.connect_readonly() as conn:
            if series.is_series_id(text):
                found = series.get_series(conn, text, start=start.date() if start else None, limit=limit or (series.MAX_VALUES if as_csv else 25))
                if found is None:
                    raise typer.BadParameter(f"no series {text}")
                about, rows, more = found["series"], found["values"], found["more"]
            else:
                about, rows = None, series.find_series(conn, text, limit=limit or 25)["series"]
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from None
    if as_csv:
        _print_table(rows)
    elif about:
        typer.echo(f"{about['title']} ({about['frequency']}, {about['unit']})\n{about['publisher']}; {about['detail']}")
        for row in rows:
            typer.echo(f"{row['period']}  {row['status'] if row['amount'] is None else _number(row['amount'])}")
    else:
        for row in rows:
            typer.echo(f"{row['id']}  {row['title']} ({row['frequency']}, {row['unit']}, {row['first_period']} to {row['last_period']}; {row['detail']})")
        typer.echo(f"{len(rows)} series. Run `research-db series ID` for the values." if rows else "No series has all of these words.")
    if more:
        typer.echo(f"Only the newest {len(rows)} values are shown; --limit shows more.", err=True)


@app.command("census")
def census_command(
    text: str = typer.Argument(..., help="Words such as 'median rent', a table id such as B19013, or a figure id such as B19013_001."),
    place: str | None = typer.Option(None, "--place", help="A place by name, code or geo_id: the figure in every release held."),
    level: str | None = typer.Option(None, "--level", help="A kind of place (county, city, tract, zip, ...): the figure for all of them. With --place, the kind to look for."),
    year: int | None = typer.Option(None, "--year", help="Release for --level; default the newest held."),
    one_year: bool = typer.Option(False, "--one-year", help="For --level: figures of a single year, for places of 65,000 people or more."),
    state: str | None = typer.Option(None, "--state", help="For --level: only this state (two-digit code)."),
    lowest_first: bool = typer.Option(False, "--lowest-first", help="For --level: start with the lowest."),
    limit: int | None = typer.Option(None, min=1, help="Most rows to show. Default 25; with --csv and --level, all places."),
    as_csv: bool = typer.Option(False, "--csv", help="Print comma-separated values."),
) -> None:
    """Find a Census survey figure, follow it for one place over the years, or compare all places of one kind."""
    from .web import census, queries

    if (place or level) and not census.is_figure_id(text):
        raise typer.BadParameter("--place and --level need a figure id such as B19013_001; search for its words first")
    heading: list[str] = []
    ending = ""
    more = False
    try:
        with queries.connect_readonly() as conn:
            if place:
                choices = census.find_places(conn, place, level=level, limit=limit or 25)["places"]
                exact = [one for one in choices if place.strip().lower() in (one["geo_id"].lower(), (one["name"] or "").lower())]
                if len(exact or choices) != 1:
                    for one in exact or choices:
                        typer.echo(f"{one['geo_id']}  {one['name']} ({one['kind']})", err=True)
                    raise typer.BadParameter("several places match; give the geo_id of one" if choices else f"no place {place}")
                found = census.get_place_history(conn, text, (exact or choices)[0]["geo_id"])
                if found is None:
                    raise typer.BadParameter(f"no figure {text}")
                rows = [{"years_covered": years, **row} for name, years in census.WINDOWS.items() for row in found[name]]
                heading = [f"{found['figure']['table']}: {found['figure']['label']}", f"{found['place']['name']}; an average over five years is not comparable with a single year" + (f"; {found['note']}" if found["note"] else "")]
                lines = [f"{'5-year average to' if row['years_covered'] == 5 else 'single year':>17} {row['year']}  {_number(row['estimate']):>12}"
                         + (f" ± {_number(row['margin'])}" if row["margin"] is not None else "") + (f"  ({row['note']})" if row["note"] else "")
                         + (f"  [line then: {row['other_label']}]" if row["other_label"] else "") for row in rows]
            elif level:
                compared = census.get_figure_by_place(conn, text, level, year=year, window=1 if one_year else 5, state=state, lowest_first=lowest_first,
                                                      limit=limit or (census.MAX_PLACES if as_csv else 25))
                if compared is None:
                    raise typer.BadParameter(f"we hold no such release with {text}")
                rows, more = compared["places"], compared["more"]
                heading = [f"{compared['figure']['table']}: {compared['figure']['label']}", f"{compared['kind']}, {'single year' if one_year else '5-year average to'} {compared['year']}"]
                lines = [f"{_number(row['estimate']):>14}" + (f" ± {_number(row['margin'])}" if row["margin"] is not None else "") + f"  {row['name']}  {row['geo_id']}" for row in rows]
                ending = f"{compared['places_with_a_figure']} places have a figure, {compared['places_without_a_figure']} have none."
            else:
                searched = census.find_figures(conn, text, limit=limit or 25)
                more = searched["more"]
                rows = [{"id": one["id"], "label": one["label"], "table": one["table"], "universe": one["universe"], **{name: " ".join(map(str, one["releases"][name])) for name in census.WINDOWS}}
                        for one in searched["figures"]]
                lines = [f"{one['id']}  {one['label']}  [{one['table']}; {one['lines_in_table']} lines]" for one in searched["figures"]]
                ending = f"{len(rows)} figures. Add --place or --level to a figure id for its values." if rows else "No figure has all of these words."
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from None
    if as_csv:
        _print_table(rows)
    else:
        typer.echo("\n".join([*heading, *lines, *([ending] if ending else [])]))
    if more:
        typer.echo(f"Only the first {len(rows)} are shown; --limit shows more.", err=True)


@app.command("doctor")
def doctor_cmd(
    json_output: bool = typer.Option(False, "--json", help="Print JSON output."),
) -> None:
    """Check database, PostGIS, disk space, telemetry/OTel, API keys, and services."""
    from .doctor import doctor_exit_code, format_report, run_doctor

    checks = run_doctor()
    typer.echo(format_report(checks, as_json=json_output))
    code = doctor_exit_code(checks)
    if code:
        raise typer.Exit(code)


@app.command("serve")
def serve(
    host: str = typer.Option("127.0.0.1", help="Host interface to bind."),
    port: int = typer.Option(8080, min=1, max=65535, help="Port to listen on."),
) -> None:
    """Start the read-only Investigative Explorer web server and JSON API."""
    from .web.api import run_server

    run_server(host=host, port=port)


@app.command("mcp-serve")
def mcp_serve() -> None:
    """Start the read-only Warehouse MCP server over stdio for AI agents."""
    from .web.mcp_server import serve_stdio

    serve_stdio()


if __name__ == "__main__":
    app()
