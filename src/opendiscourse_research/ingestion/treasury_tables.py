"""Load every table of Fiscal Data, the Treasury's open data service: debt, receipts, spending, auctions, interest and trust funds.

``inventory/treasury_tables.json`` is a saved copy of the Treasury's own catalogue: its tables, columns and meanings. Each published
table has a table of its own in the schema ``treasury`` (ADR 0014). A long table is fetched one year at a time, a short one whole.
Each piece is kept as one file and replaced in one transaction, which ends only when the stored rows equal the file.
"""

from __future__ import annotations

import gzip
import io
import json
import re
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx
import psycopg
from psycopg import Connection, sql

from ..artifact_storage import retain_downloaded_bytes, retained_path
from ..db import connect
from ..repositories.legislation import register_artifact
from .base import client
from .bulk import data_root
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "treasury.fiscal_data"
API = "https://api.fiscaldata.treasury.gov"
CATALOGUE = f"{API}/services/dtg/metadata/"
CATALOGUE_FILE = Path(__file__).resolve().parents[3] / "inventory" / "treasury_tables.json"
PAGE = 10_000
#: Tables with more rows are fetched by year: late pages of a long table are slow.
LONG = 50_000
#: Columns that repeat a part of ``record_date``. They are compared with it and not stored.
CALENDAR: dict[str, Callable[[date], int]] = {
    "record_calendar_year": lambda d: d.year, "record_calendar_quarter": lambda d: (d.month + 2) // 3,
    "record_calendar_month": lambda d: d.month, "record_calendar_day": lambda d: d.day,
    "record_fiscal_year": lambda d: d.year + (d.month > 9), "record_fiscal_quarter": lambda d: (d.month + 2) % 12 // 3 + 1,
}
#: PostgreSQL cuts names at 63 letters; these ten published names are longer than 50.
SHORT_NAMES = {
    "pdo2_offerings_marketable_securities_other_regular_weekly_treasury_bills": "pdo2_offerings_other_than_weekly_bills",
    "ofs1_distribution_federal_securities_class_investors_type_issues": "ofs1_distribution_federal_securities",
    "uranium_enrichment_decontamination_decommissioning_fund_results": "uranium_decommissioning_fund_results",
    "uranium_enrichment_decontamination_decommissioning_fund_expected": "uranium_decommissioning_fund_expected",
    "leaking_underground_storage_tank_trust_fund_results": "leaking_storage_tank_trust_fund_results",
    "leaking_underground_storage_tank_trust_fund_expected": "leaking_storage_tank_trust_fund_expected",
    "wool_research_development_promotion_trust_fund_results": "wool_research_trust_fund_results",
    "wool_research_development_promotion_trust_fund_expected": "wool_research_trust_fund_expected",
    "patient_centered_outcomes_research_trust_fund_results": "patient_outcomes_trust_fund_results",
    "patient_centered_outcomes_research_trust_fund_expected": "patient_outcomes_trust_fund_expected",
}
#: Columns whose contents break the type the catalogue states: words, whole dates in a column called a year, whole numbers with decimals.
STORED_AS = {
    ("ffo5_internal_revenue_by_state", "revenue_fiscal_year"): "date", ("ffo6_customs_border_protection_collections", "collection_fiscal_year"): "date",
    ("treasury_securities_auctions_v2", "comp_bid_expression"): "text", ("auctions_query", "currently_outstanding"): "numeric",
}
#: Tables that print an asterisk in place of some amounts. The amount is then empty, and the column ``marks`` says what was printed.
MARKED = frozenset({"mspd_table_2", "mspd_table_3", "mspd_table_3_market", "mspd_table_3_nonmarket"})
_MARK = re.compile(r"\*|\(\*\)")
_TYPES = {"STRING": "text", "DATE": "date", "YEAR": "smallint", "QUARTER": "smallint", "MONTH": "smallint", "DAY": "smallint", "INTEGER": "bigint", "NUMBER": "numeric"}
_PARSE: dict[str, Callable[[str], Any]] = {"text": str, "date": date.fromisoformat, "smallint": int, "bigint": int, "numeric": Decimal}


@dataclass(frozen=True)
class Column:
    """One published column: the Treasury's type for it, and ours (``None`` when it only repeats ``record_date``)."""

    name: str
    title: str
    published_type: str
    meaning: str
    stored_type: str | None


@dataclass(frozen=True)
class PublishedTable:
    """One published table."""

    name: str
    path: str
    dataset: str
    title: str
    description: str
    row_means: str
    frequency: str
    by_year: str | None
    columns: tuple[Column, ...]

    @property
    def stored(self) -> tuple[Column, ...]:
        return tuple(c for c in self.columns if c.stored_type)

    @property
    def names(self) -> tuple[str, ...]:
        """The columns of our table, in order."""
        return (*(c.name for c in self.stored), *(("marks",) if self.name in MARKED else ()))


def stored_type(table: str, column: str, published: str, *, dated: bool) -> str | None:
    """The PostgreSQL type for a published column."""
    if dated and column in CALENDAR:
        return None
    if special := STORED_AS.get((table, column)):
        return special
    if published.startswith(("CURRENCY", "PERCENTAGE")):
        return "numeric"
    if published not in _TYPES:
        raise ValueError(f"{table}.{column}: the Treasury uses a new type, {published}")
    return _TYPES[published]


def condense(catalogue: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the loader needs of the Treasury's catalogue, ready to be saved in ``CATALOGUE_FILE``."""
    found = []
    for dataset in catalogue:
        for api in dataset["apis"]:
            if not api.get("endpoint_txt"):  # listed without data behind an address
                continue
            path = "/" + api["endpoint_txt"].strip("/")
            published = path.rsplit("/", 1)[-1]
            fields = sorted(api["fields"], key=lambda f: f["sort_order_nbr"])
            names = [f["column_name"] for f in fields]
            date_column = next((c for c in ("record_date", "eff_date", "index_date") if c in names), None)
            found.append({
                "name": SHORT_NAMES.get(published, published), "path": path, "dataset": dataset["title"], "title": api["table_name"],
                "description": api["table_description"] or "", "row_means": api["row_definition"] or "", "frequency": api["update_frequency"] or "",
                "by_year": date_column if int(api["row_count"] or 0) > LONG else None,
                "columns": [[f["column_name"], f["pretty_name"], f["data_type"], " ".join((f["definition"] or "").split())] for f in fields],
            })
    return sorted(found, key=lambda t: t["name"])


@lru_cache
def tables(path: Path = CATALOGUE_FILE) -> dict[str, PublishedTable]:
    """Every published table of the saved catalogue, by its name in the database."""
    result = {}
    for entry in json.loads(path.read_text(encoding="utf-8")):
        dated = any(c[0] == "record_date" for c in entry["columns"])
        columns = tuple(Column(name, title, kind, meaning, stored_type(entry["name"], name, kind, dated=dated)) for name, title, kind, meaning in entry["columns"])
        result[entry["name"]] = PublishedTable(**{**entry, "columns": columns})
    return result


def differences(saved: dict[str, PublishedTable], live: Iterable[dict[str, Any]]) -> dict[str, str]:
    """How the live catalogue differs from the saved one, by table. A table named here has changed and must not be loaded as before."""
    now = {t["name"]: t for t in condense(live)}
    found = {name: "new table, not loaded; add it to inventory/treasury_tables.json with a migration" for name in now.keys() - saved.keys()}
    found |= {name: "no longer in the Treasury's catalogue" for name in saved.keys() - now.keys()}
    for name in saved.keys() & now.keys():
        before = {c.name: c.published_type for c in saved[name].columns}
        after = {c[0]: c[2] for c in now[name]["columns"]}
        if before != after:
            changed = sorted(c for c in before.keys() | after.keys() if before.get(c) != after.get(c))
            found[name] = f"its columns changed: {', '.join(changed)}"
        elif saved[name].path != now[name]["path"]:
            found[name] = f"its address changed to {now[name]['path']}"
    return found


def read_piece(table: PublishedTable, content: bytes) -> Iterator[tuple[Any, ...]]:
    """Typed rows of one kept file, without the columns that repeat ``record_date``, each of which is compared with it first."""
    with gzip.open(io.BytesIO(content), "rt", encoding="utf-8") as lines:
        head = json.loads(next(lines))
        if set(head["columns"]) != {c.name for c in table.columns}:
            raise ValueError(f"{table.name}: the columns differ from the saved catalogue: {sorted(set(head['columns']) ^ {c.name for c in table.columns})}")
        place = {name: number for number, name in enumerate(head["columns"])}
        wanted = [(c.name, place[c.name], _PARSE[c.stored_type], table.name in MARKED and c.stored_type == "numeric") for c in table.stored if c.stored_type]
        repeated = [(c.name, place[c.name]) for c in table.columns if not c.stored_type]
        for number, line in enumerate(lines, 1):
            row = json.loads(line)
            if repeated:
                stated = row[place["record_date"]]
                day = None if stated == "null" else date.fromisoformat(stated)
                for name, at in repeated:
                    if row[at] != "null" if day is None else row[at] == "null" or int(row[at]) != CALENDAR[name](day):
                        raise ValueError(f"{table.name} row {number}: {name} is {row[at]!r} but record_date is {stated}")
            values: list[Any] = []
            marks = []
            for name, at, parse, may_be_marked in wanted:
                text = row[at]
                if not isinstance(text, str) or text.startswith("'-"):
                    raise ValueError(f"{table.name} row {number}: {name} holds {text!r}, a form not seen before")
                if may_be_marked and _MARK.fullmatch(text.strip()):
                    marks.append(f"{name} {text.strip()}")
                    text = "null"
                try:
                    values.append(None if text in ("null", "") else parse(text))
                except (ValueError, ArithmeticError):
                    raise ValueError(f"{table.name} row {number}: {name} holds {text!r}, which is not what the catalogue says") from None
            if table.name in MARKED:
                values.append("; ".join(marks) or None)
            yield tuple(values)


def _fingerprint(rows: Iterable[tuple[Any, ...]]) -> tuple[int, int]:
    """Count and order-free sum of the rows, to compare a file with a table within one process."""
    count = total = 0
    for row in rows:
        count += 1
        total = (total + hash(row)) & 0xFFFFFFFFFFFFFFFF
    return count, total


class TreasuryTablesConnector(BaseConnector):
    """Fetch what is missing or has changed, one table after another. A table that fails is named in the result, and the others go on."""

    source_id = SOURCE_ID

    def __init__(self, *, only: Iterable[str] = (), everything: bool = False, report: Callable[[str], None] | None = None,
                 http: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        super().__init__()
        self.saved = tables()
        chosen = list(only)
        if unknown := set(chosen) - self.saved.keys():
            raise ValueError(f"unknown Treasury table: {', '.join(sorted(unknown))}; the names are in treasury.published_table")
        self.chosen = chosen or sorted(self.saved)
        self.everything = everything
        self._report = report or (lambda text: None)
        self._http, self._sleep = http, sleep
        self.problems: dict[str, str] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"tables": self.chosen if len(self.chosen) < len(self.saved) else "all", "everything": self.everything}

    def _get(self, url: str, params: dict[str, Any] | None = None) -> Any:
        assert self._http is not None
        for attempt in range(1, 7):
            try:
                response = self._http.get(url, params=params)
                if response.status_code == 200:
                    return response.json()
                problem = f"HTTP {response.status_code}"
                if response.status_code < 500 and response.status_code != 429:
                    break
            except (httpx.TransportError, json.JSONDecodeError) as error:
                problem = type(error).__name__
            if attempt < 6:
                self._sleep(2.0 * 2**attempt)
        raise RuntimeError(f"the Treasury did not answer {url} ({problem})")

    @staticmethod
    def _filter(table: PublishedTable, year: int) -> dict[str, str]:
        return {"filter": f"{table.by_year}:gte:{year}-01-01,{table.by_year}:lte:{year}-12-31"} if year else {}

    def _count(self, table: PublishedTable, year: int = 0) -> int:
        answer = self._get(API + table.path, {"format": "json", "page[size]": 1, **self._filter(table, year)})
        return int(answer["meta"]["total-count"])

    def fetch(self, table: PublishedTable, year: int) -> tuple[bytes, int, int]:
        """One piece as a packed file, the same bytes for the same data: a line about it, then one line for each row. Also the rows in it and the rows the Treasury states.

        The Treasury states a few more rows than it serves for some tables: its last page ends early, whatever the order or page size.
        What it serves is kept, and both counts are recorded, so that the check ``treasury-complete`` can report the difference.
        """
        order = ""  # a fixed order keeps pages from overlapping; the address may not grow too long
        for column in table.columns:
            if len(order) + len(column.name) < 1500:
                order += ("," if order else "") + column.name
        packed = io.BytesIO()
        seen: set[int] = set()
        columns: list[str] = []
        rows, page = 0, 1
        with gzip.GzipFile(fileobj=packed, mode="wb", mtime=0) as out:
            while True:
                answer = self._get(API + table.path, {"format": "json", "page[number]": page, "page[size]": PAGE, "sort": order, **self._filter(table, year)})
                total = int(answer["meta"]["total-count"])
                if page == 1:
                    expected = total
                    columns = list(answer["data"][0]) if answer["data"] else [c.name for c in table.columns]
                    out.write(json.dumps({"table": table.path, "year": year or None, "rows": total, "columns": columns}).encode() + b"\n")
                if total != expected:
                    raise RuntimeError("the table changed while it was read")
                for record in answer["data"]:
                    if list(record) != columns:
                        raise ValueError("a row has other columns than the first")
                    line = json.dumps(list(record.values()), ensure_ascii=False, separators=(",", ":")).encode()
                    seen.add(hash(line))
                    out.write(line + b"\n")
                rows += len(answer["data"])
                if rows >= total or not answer["data"] or page >= int(answer["meta"]["total-pages"]):
                    break
                page += 1
                self._report(f"{table.name}{f' {year}' if year else ''}: {rows:,} of {total:,} rows")
        if rows > expected or not rows and expected or page < -(-expected // PAGE):
            raise RuntimeError(f"{rows:,} rows arrived of {expected:,}")
        if rows < expected:
            self._report(f"{table.name}{f' {year}' if year else ''}: the Treasury states {expected:,} rows and serves {rows:,}")
        if page > 1 and len(seen) != rows:
            raise RuntimeError(f"{rows - len(seen):,} rows arrived twice, so the pages may overlap")
        return packed.getvalue(), rows, expected

    def _load_piece(self, table: PublishedTable, year: int) -> int:
        """Fetch, keep and store one piece. Returns the rows written; 0 when the file is the one already loaded."""
        content, rows, stated = self.fetch(table, year)
        checksum = sha256(content).hexdigest()
        with connect() as conn:
            held = conn.execute("SELECT a.checksum_sha256 AS sum FROM treasury.table_file f JOIN ingest.artifact a ON a.artifact_id = f.source_artifact_id WHERE f.table_name = %s AND f.year = %s",
                                (table.name, year)).fetchone()
            if held and held["sum"] == checksum:
                conn.execute("UPDATE treasury.table_file SET loaded_at = now(), stated_count = %s WHERE table_name = %s AND year = %s", (stated, table.name, year))
                return 0
            what = str(year) if year else "all"
            path = retain_downloaded_bytes(content, checksum, retained_path(data_root() / "treasury" / "fiscal_data" / table.name / f"{what}.jsonl.gz", checksum))
            artifact = register_artifact(SOURCE_ID, API + table.path, str(path), f"{table.name}:{what}", checksum_sha256=checksum, bytes_downloaded=len(content),
                                         content_type="application/gzip", metadata={"table": table.name, "year": year or None, "rows": rows}, conn=conn)["artifact_id"]
            self._store(conn, table, year, content, rows)
            conn.execute("""INSERT INTO treasury.table_file (table_name, year, row_count, stated_count, source_artifact_id) VALUES (%s, %s, %s, %s, %s)
                            ON CONFLICT (table_name, year) DO UPDATE SET row_count = excluded.row_count, stated_count = excluded.stated_count, loaded_at = now(), source_artifact_id = excluded.source_artifact_id""",
                         (table.name, year, rows, stated, artifact))
        return rows

    @staticmethod
    def _store(conn: Connection[Any], table: PublishedTable, year: int, content: bytes, rows: int) -> None:
        name = sql.Identifier("treasury", table.name)
        columns = sql.SQL(", ").join(sql.Identifier(c) for c in table.names)
        where = sql.SQL("")
        if year:
            where = sql.SQL(" WHERE {} BETWEEN {} AND {}").format(sql.Identifier(str(table.by_year)), sql.Literal(date(year, 1, 1)), sql.Literal(date(year, 12, 31)))
        conn.execute(sql.SQL("DELETE FROM {}{}").format(name, where))
        with conn.cursor(row_factory=psycopg.rows.tuple_row) as cur, cur.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(name, columns)) as copy:
            for row in read_piece(table, content):
                copy.write_row(row)
        with conn.cursor("stored", row_factory=psycopg.rows.tuple_row) as cur:
            cur.itersize = PAGE
            stored = _fingerprint(cur.execute(sql.SQL("SELECT {} FROM {}{}").format(columns, name, where)))
        if stored != _fingerprint(read_piece(table, content)) or stored[0] != rows:
            raise RuntimeError("the stored rows differ from the file; nothing was changed")

    def _load_table(self, table: PublishedTable, live: dict[str, Any]) -> int:
        with connect() as conn:
            held = {r["year"]: r for r in conn.execute("SELECT year, row_count, loaded_at::date AS day FROM treasury.table_file WHERE table_name = %s", (table.name,))}
        years = [0]
        if table.by_year:
            years = list(range(date.fromisoformat(live["earliest_date"]).year, date.fromisoformat(live["latest_date"]).year + 1))
        recent = years[-2:]
        if not self.everything and all(y in held for y in years) and date.fromisoformat(live["last_updated"]) < min(held[y]["day"] for y in recent):
            return 0
        written = 0
        for year in years:
            if self.everything or year not in held or year in recent:
                self._report(f"{table.name}{f' {year}' if year else ''}")
                written += self._load_piece(table, year)
        if table.by_year:
            written += self._settle(table, years, set(held) - set(recent))
        return written

    def _settle(self, table: PublishedTable, years: list[int], older: set[int]) -> int:
        """All years together must hold the whole table; when they do not, an older year was revised or a row has no date."""
        def missing() -> int:
            with connect() as conn:
                row = conn.execute("SELECT coalesce(sum(stated_count), 0) AS n FROM treasury.table_file WHERE table_name = %s", (table.name,)).fetchone()
            return self._count(table) - int(row["n"])  # type: ignore[index]

        written = 0
        if missing():
            with connect() as conn:
                counts = {r["year"]: r["stated_count"] for r in conn.execute("SELECT year, stated_count FROM treasury.table_file WHERE table_name = %s", (table.name,))}
            for year in sorted(older & set(years)):
                if self._count(table, year) != counts[year]:
                    written += self._load_piece(table, year)
            if gap := missing():
                raise RuntimeError(f"the years {years[0]}-{years[-1]} together differ from the whole table by {gap:,} rows")
        return written

    def _describe(self, live: dict[str, dict[str, Any]]) -> None:
        """Bring the two lists of tables and columns up to date with the saved catalogue."""
        with connect() as conn, conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO treasury.published_table (table_name, dataset, title, description, row_means, update_frequency, api_path, first_date, last_date, last_updated)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (table_name) DO UPDATE SET dataset = excluded.dataset, title = excluded.title, description = excluded.description, row_means = excluded.row_means,
                     update_frequency = excluded.update_frequency, api_path = excluded.api_path, first_date = excluded.first_date, last_date = excluded.last_date, last_updated = excluded.last_updated""",
                [(t.name, t.dataset, t.title, t.description, t.row_means, t.frequency, t.path, *(live.get(t.name, {}).get(k) for k in ("earliest_date", "latest_date", "last_updated"))) for t in self.saved.values()])
            cur.executemany(
                """INSERT INTO treasury.published_column (table_name, position, column_name, title, published_type, stored_type, meaning) VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (table_name, column_name) DO UPDATE SET position = excluded.position, title = excluded.title, published_type = excluded.published_type,
                     stored_type = excluded.stored_type, meaning = excluded.meaning""",
                [(t.name, n, c.name, c.title, c.published_type, c.stored_type, c.meaning) for t in self.saved.values() for n, c in enumerate(t.columns, 1)])

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        own = self._http is None
        self._http = self._http or client()
        written = 0
        try:
            catalogue = self._get(CATALOGUE)
            catalogue = catalogue if isinstance(catalogue, list) else list(catalogue.values())
            changed = differences(self.saved, catalogue)
            live = {}
            for dataset in catalogue:
                for api in dataset["apis"]:
                    if api.get("endpoint_txt"):
                        published = api["endpoint_txt"].strip("/").rsplit("/", 1)[-1]
                        live[SHORT_NAMES.get(published, published)] = api
            self._describe(live)
            self.problems = {name: why for name, why in changed.items() if name in self.chosen or name not in self.saved}
            for name in self.chosen:
                if name in changed:
                    continue
                try:
                    rows = self._load_table(self.saved[name], live[name])
                except (RuntimeError, ValueError, psycopg.DataError) as error:
                    self.problems[name] = str(error).splitlines()[0]
                    continue
                written += rows
        finally:
            if own:
                self._http.close()
                self._http = None
        run.record_count = written
        if self.problems:
            run.mark_partial()
        run.record_target("treasury.*", inserted=written, status="partial" if self.problems else "succeeded")
        self.result = {"tables": len(self.chosen), "rows_written": written, "finished": not self.problems, "problems": self.problems}
        return ctx
