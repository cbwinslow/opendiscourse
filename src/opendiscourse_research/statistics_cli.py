"""``research-db load-statistics``: national statistics for places from the files ``download-census`` keeps."""

from __future__ import annotations

import json

import typer

from .db import apply_migrations
from .feedback import spinner
from .ingestion.census_files import products
from .ingestion.connector import run_connector


def load_statistics(
    product: str = typer.Argument("", help="A product name; leave empty to see them all."),
    year: int = typer.Option(0, "--year", help="One release year."),
    reload: bool = typer.Option(False, "--reload", help="Load again although the same files are loaded."),
    refresh: bool = typer.Option(False, "--refresh", help="Ask the publisher for newer files first."),
) -> None:
    """Load one release of poverty, health insurance, building permits, house prices or regional accounts, checked value by value."""
    try:
        from .ingestion.national_statistics import (
            STATISTICS,
            NationalStatisticsConnector,
        )
    except ModuleNotFoundError as exc:
        typer.secho(f"load-statistics needs {exc.name}; run `uv sync --extra ingest`", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    if not product:
        for name in STATISTICS:
            item = products()[name]
            typer.echo(f"{name}: {item.title} ({item.years[0]}-{item.years[-1]})")
        return
    try:
        apply_migrations()
        with spinner(f"Loading {product} {year}") as update:
            connector = NationalStatisticsConnector(product, year, reload=reload, refresh=refresh, report=update)
            run_connector(connector)
    except Exception as exc:
        typer.secho(f"load-statistics failed: {exc} (nothing was changed)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(connector.result))
