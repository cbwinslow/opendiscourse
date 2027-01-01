"""``research-db download-census`` and ``load-survey-records``: whole national Census file sets."""

from __future__ import annotations

import json

import typer

from .db import apply_migrations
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


def load_survey_records(
    year: int = typer.Option(..., "--year", help="Survey year, 2000-2024."),
    reload: bool = typer.Option(False, "--reload", help="Replace a year that is already loaded."),
) -> None:
    """Load every person and home of one Census survey year, checked against the file and the publisher's totals.

    Exit 2 means the year is loaded exactly as published but some of the publisher's own totals differ.
    """
    try:
        from .ingestion.survey_records import SurveyRecordsConnector
    except ModuleNotFoundError as exc:
        typer.secho(f"load-survey-records needs {exc.name}; run `uv sync --extra ingest`", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    try:
        apply_migrations()
        with spinner(f"Loading survey records {year}") as update:
            connector = SurveyRecordsConnector(year, reload=reload, report=update)
            run_connector(connector)
    except Exception as exc:
        typer.secho(f"load-survey-records failed: {exc} (nothing was changed; downloaded files are kept)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(connector.result, default=str))
    if connector.result.get("totals_that_differ"):
        raise typer.Exit(2)


def load_housing_survey(
    year: int = typer.Option(..., "--year", help="Survey year, 1973-2023; most even years since 2006 have none."),
    reload: bool = typer.Option(False, "--reload", help="Replace a year that is already loaded."),
) -> None:
    """Load every record of one American Housing Survey year, checked against the published files."""
    from .ingestion.housing_survey import HousingSurveyConnector

    try:
        apply_migrations()
        with spinner(f"Loading housing survey {year}") as update:
            connector = HousingSurveyConnector(year, reload=reload, report=update)
            run_connector(connector)
    except Exception as exc:
        typer.secho(f"load-housing-survey failed: {exc} (nothing was changed; downloaded files are kept)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(connector.result, default=str))


def load_area_tables(
    year: int = typer.Option(..., "--year", help="Release year: 2009-2024 for five-year figures, 2007-2019 and 2021-2025 for one-year figures."),
    window: int = typer.Option(5, "--window", help="Years each figure describes: 5 (every area) or 1 (areas of 65,000 people or more)."),
    reload: bool = typer.Option(False, "--reload", help="Replace a release that is already loaded."),
    groups: int | None = typer.Option(None, "--groups", min=1, help="Stop after this many groups of up to 10 tables; a rerun continues."),
) -> None:
    """Load every Census survey table for every published area of the nation, checked value by value against the files."""
    try:
        from .ingestion.acs_areas import connector_for
    except ModuleNotFoundError as exc:
        typer.secho(f"load-area-tables needs {exc.name}; run `uv sync --extra ingest`", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    try:
        apply_migrations()
        with spinner(f"Loading {window}-year area tables {year}") as update:
            connector = connector_for(year, window, reload=reload, groups=groups, report=update)
            run_connector(connector)
    except Exception as exc:
        typer.secho(f"load-area-tables failed: {exc} (finished groups are kept; a rerun continues)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(connector.result, default=str))


def load_decennial(
    year: int = typer.Option(2020, "--year", help="Census year: 2000, 2010 or 2020."),
    congress: int = typer.Option(0, "--congress", help="118 or 119: the 2020 census for the districts of that Congress and the state legislative districts of its time."),
    redistricting: bool = typer.Option(False, "--redistricting", help="The 2020 redistricting file: race, voting age, group quarters and vacancy for voting districts."),
    islands: bool = typer.Option(False, "--islands", help="The 2020 census of American Samoa, Guam, the Northern Mariana Islands and the U.S. Virgin Islands."),
    reload: bool = typer.Option(False, "--reload", help="Replace a census that is already loaded."),
    parts: int | None = typer.Option(None, "--parts", min=1, help="Stop after this many of the 44 (2010: 48, 2000: 39) file parts; a rerun continues."),
) -> None:
    """Load every table of the decennial census for every area down to the block, checked figure by figure against the files."""
    try:
        from .ingestion.decennial_areas import DecennialAreasConnector
        from .ingestion.decennial_islands import load_islands
    except ModuleNotFoundError as exc:
        typer.secho(f"load-decennial needs {exc.name}; run `uv sync --extra ingest`", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    try:
        if islands and (year != 2020 or congress or redistricting):
            raise ValueError("--islands is a census of its own: 2020, without --congress or --redistricting")
        apply_migrations()
        if islands:
            with spinner("Loading the 2020 census of the island territories") as update:
                typer.echo(json.dumps(load_islands(reload=reload, parts=parts, report=update), default=str))
            return
        with spinner(f"Loading the {year} census") as update:
            connector = DecennialAreasConnector(year, congress=congress, redistricting=redistricting, reload=reload, parts=parts, report=update)
            run_connector(connector)
    except Exception as exc:
        typer.secho(f"load-decennial failed: {exc} (finished tables are kept; a rerun continues)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(connector.result, default=str))


def load_test_counties(reload: bool = typer.Option(False, "--reload", help="Replace the records already loaded.")) -> None:
    """Load the Census survey's 1996-1998 test counties: seven county areas, never the whole country."""
    from .ingestion.test_counties import TestCountiesConnector

    try:
        apply_migrations()
        with spinner("Loading the 1996-1998 test counties") as update:
            connector = TestCountiesConnector(reload=reload, report=update)
            run_connector(connector)
    except Exception as exc:
        typer.secho(f"load-test-counties failed: {exc} (nothing was changed; downloaded files are kept)", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(connector.result, default=str))
