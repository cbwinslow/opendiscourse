"""``research-db download-census``: list or keep a whole national Census file set."""

from __future__ import annotations

import json

import typer

from .feedback import spinner
from .ingestion.census_files import CensusFilesConnector, products, select_files
from .ingestion.connector import run_connector


def download_census(
    product: str = typer.Argument("", help="A product name; leave empty to see them all."),
    year: int = typer.Option(0, "--year", help="One release year."),
    preview: bool = typer.Option(False, "--preview", help="List the files and sizes without downloading."),
) -> None:
    """Keep every file of one Census publication for one year. Refuses a set that leaves out any state."""
    catalog = products()
    if not product:
        for item in catalog.values():
            typer.echo(f"{item.name}: {item.title} ({item.years[0]}-{item.years[-1]})")
        return
    if product not in catalog:
        typer.secho(f"unknown product {product}; choose from {', '.join(catalog)}", err=True, fg=typer.colors.RED)
        raise typer.Exit(2)
    try:
        if preview:
            files = select_files(catalog[product], year)
            typer.echo(json.dumps({
                "product": product, "year": year, "files": len(files), "gigabytes": round(sum(f.bytes or 0 for f in files) / 1e9, 2),
                "names": [f.name for f in files[:12]],
            }))
            return
        with spinner(f"Downloading {product} {year}") as update:
            connector = CensusFilesConnector(catalog[product], year, report=update)
            run_connector(connector)
        typer.echo(json.dumps(connector.result))
    except Exception as exc:
        typer.secho(f"download-census failed: {exc} (a rerun continues where it stopped)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc
