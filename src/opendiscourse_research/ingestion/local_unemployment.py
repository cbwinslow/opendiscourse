"""Load unemployment, employment and the labor force by month for every area BLS publishes them for.

The Bureau of Labor Statistics (BLS) refuses programs on its website, so its list of areas is out of reach. Its data service
answers 500 requests a day to a free key, 50 series each, and says so when a series does not exist. The loader therefore
asks about every state, county, metro area, city and New England town of the Census place list and records each answer:
an area is either loaded or recorded as not published. It then reads the whole history of each published area.

A day's limit does not cover everything. A run stops at its limit, keeps what it has, and the next run goes on from there.
Later runs read only what is due: the current years each month, and all years once a year, when BLS revises them.
"""

from __future__ import annotations

import gzip
import json
import re
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from itertools import islice
from typing import Any

import httpx
from psycopg import Connection

from ..artifact_storage import retain_downloaded_bytes, retained_path
from ..config import settings
from ..db import connect
from ..repositories.legislation import register_artifact
from .base import client
from .bulk import data_root
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "bls.laus"
URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
SERIES_PER_REQUEST, YEARS_PER_REQUEST = 50, 20
#: Left free of the 500 a day, for the other BLS data and for trying things out.
REQUESTS_A_DAY = 450
#: A year's figures change every month until the next year's revision; older ones once a year.
CURRENT_DAYS, OLDER_DAYS = 25, 330
MEASURES = {3: "unemployment_rate", 4: "unemployed", 5: "employed", 6: "labor_force", 7: "employment_ratio", 8: "participation_rate", 9: "population"}
_SHARES = {3, 7, 8}
_MAIN = {3, 4, 5, 6}
_COLUMNS = ("area_code", "seasonally_adjusted", "year", "month", *MEASURES.values(), "notes")
_NEW_ENGLAND = ["09", "23", "25", "33", "44", "50"]
_STATES = {pair[:2]: pair[2:] for pair in ["AL01", "AK02", "AZ04", "AR05", "CA06", "CO08", "CT09", "DE10", "DC11", "FL12", "GA13", "HI15", "ID16", "IL17", "IN18", "IA19", "KS20", "KY21", "LA22", "ME23", "MD24", "MA25", "MI26", "MN27", "MS28", "MO29", "MT30", "NE31", "NV32", "NH33", "NJ34", "NM35", "NY36", "NC37", "ND38", "OH39", "OK40", "OR41", "PA42", "RI44", "SC45", "SD46", "TN47", "TX48", "UT49", "VT50", "VA51", "WA53", "WV54", "WI55", "WY56", "PR72"]}
_ABSENT = re.compile(r"Series does not exist for Series (\S+)")
Row = tuple[Any, ...]


@dataclass(frozen=True)
class Kind:
    """A kind of area: its first year, and the measures published without and with seasonal adjustment."""

    name: str
    first_year: int
    measures: dict[bool, tuple[int, ...]]


KINDS = (
    Kind("state", 1976, {False: (3, 4, 5, 6, 7, 8, 9), True: (3, 4, 5, 6, 7, 8)}),
    Kind("division", 1976, {False: (3, 4, 5, 6), True: (3, 4, 5, 6)}),
    Kind("county", 1990, {False: (3, 4, 5, 6)}),
    Kind("metro", 1990, {False: (3, 4, 5, 6)}),
    Kind("city", 1990, {False: (3, 4, 5, 6)}),
)


class DayIsUsedUp(Exception):
    """BLS, or this run's own limit, allows no more requests today."""


def series_id(area: str, measure: int, adjusted: bool) -> str:
    return f"LA{'S' if adjusted else 'U'}{area}{measure:02d}"


def area_code(prefix: str) -> str:
    return prefix.ljust(15, "0")


def windows(kind: Kind, this_year: int) -> list[int]:
    """First years of the pieces a history is read in, newest first."""
    return list(range(kind.first_year, this_year + 1, YEARS_PER_REQUEST))[::-1]


def candidates(conn: Connection[Any], kind: str) -> dict[str, str | None]:
    """Every area code worth asking about, with the Census code it stands for."""
    if kind == "division":  # BLS numbers regions and divisions itself, with two digits
        return {area_code(f"RD{number:02d}"): None for number in range(100)}
    if kind == "metro":
        found: dict[str, str | None] = {}
        for row in conn.execute("SELECT geoid, name FROM core.geography WHERE geography_type = 'cbsa' AND geoid ~ '^[0-9]{5}$' ORDER BY geoid"):
            for state in re.findall(r"\b[A-Z]{2}\b", (row["name"] or "").rsplit(",", 1)[-1]):
                if state in _STATES:
                    found |= {area_code(prefix + _STATES[state] + row["geoid"]): row["geoid"] for prefix in ("MT", "MC")}
        return found
    prefix, wanted = {"state": ("ST", "geography_type = 'state' AND geoid ~ '^[0-9]{2}$'"), "county": ("CN", "geography_type = 'county' AND geoid ~ '^[0-9]{5}$'"),
                      "city": ("CT", "geography_type = 'place' AND geoid ~ '^[0-9]{7}$'")}[kind]
    codes = {area_code(prefix + r["geoid"]): r["geoid"] for r in conn.execute(f"SELECT geoid FROM core.geography WHERE {wanted} ORDER BY geoid")}
    if kind == "city":  # New England's towns are cut from counties, and BLS codes them like cities
        for row in conn.execute("SELECT geoid FROM core.geography WHERE geography_type = 'county_subdivision' AND geoid ~ '^[0-9]{10}$' AND left(geoid, 2) = ANY(%s) ORDER BY geoid", (_NEW_ENGLAND,)):
            codes.setdefault(area_code("CT" + row["geoid"][:2] + row["geoid"][5:]), row["geoid"])
    return codes


def _number(text: str, measure: int, where: str) -> Decimal | int | None:
    if text == "-":  # BLS published the month without a figure
        return None
    if not re.fullmatch(r"\d+(\.\d+)?" if measure in _SHARES else r"\d+", text):
        raise ValueError(f"{where}: {text!r} is not a figure")
    return Decimal(text) if measure in _SHARES else int(text)


def read_answer(answer: dict[str, Any], asked: Iterable[str]) -> tuple[list[Row], set[str]]:
    """Rows of one answer, one per area and month, and the series BLS says do not exist. Every series asked for must be answered."""
    asked = set(asked)
    absent = {found[1] for message in answer["message"] if (found := _ABSENT.search(message))}
    series = answer["Results"]["series"]
    if {s["seriesID"] for s in series} != asked or len(series) != len(asked) or not absent <= asked:
        raise ValueError("BLS did not answer every series that was asked for")
    figures: dict[tuple[str, bool, int, int], dict[int, Any]] = {}
    notes: dict[tuple[str, bool, int, int], set[str]] = {}
    for one in series:
        name = one["seriesID"]
        measure = int(name[-2:])
        for item in one["data"]:
            where = f"{name} {item['year']} {item['period']}"
            if not re.fullmatch(r"M(0[1-9]|1[0-3])", item["period"]):
                raise ValueError(f"{where}: unknown period")
            key = (name[3:-2], name[2] == "S", int(item["year"]), int(item["period"][1:]))
            row = figures.setdefault(key, {})
            if measure in row:
                raise ValueError(f"{where}: printed twice")
            row[measure] = _number(item["value"], measure, where)
            notes.setdefault(key, set()).update(note["code"] for note in item.get("footnotes", []) if note.get("code"))
    return [(*key, *(row.get(m) for m in MEASURES), sorted(notes[key]) or None) for key, row in sorted(figures.items())], absent


def _batches(items: Iterable[Any], size: int) -> Iterator[list[Any]]:
    source = iter(items)
    while batch := list(islice(source, size)):
        yield batch


class LocalUnemploymentConnector(BaseConnector):
    """Ask, record and load until everything due is loaded or the day's requests are used up."""

    source_id = SOURCE_ID

    def __init__(self, *, kinds: Iterable[str] = (), requests: int = REQUESTS_A_DAY, report: Callable[[str], None] | None = None,
                 http: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        super().__init__()
        chosen = set(kinds) or {k.name for k in KINDS}
        if unknown := chosen - {k.name for k in KINDS}:
            raise ValueError(f"unknown kind of area: {', '.join(sorted(unknown))}; choose from {', '.join(k.name for k in KINDS)}")
        self.kinds = [k for k in KINDS if k.name in chosen]
        self._left = requests
        self._report = report or (lambda text: None)
        self._http, self._sleep = http, sleep
        self.this_year = datetime.now(UTC).year
        self.used = 0
        self.gaps: dict[str, str] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"kinds": [k.name for k in self.kinds], "requests": self._left}

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        if not settings.bls_api_key:
            raise RuntimeError("this load needs a free BLS key: register at https://data.bls.gov/registrationEngine/ and put it in .env as BLS_API_KEY")
        return ctx

    def _ask(self, http: httpx.Client, series: list[str], first: int, last: int, *, catalog: bool) -> dict[str, Any]:
        if self._left <= 0:
            raise DayIsUsedUp(f"this run's limit of {self.used} requests is reached")
        key = str(settings.bls_api_key)
        body = {"seriesid": series, "startyear": str(first), "endyear": str(last), "annualaverage": True, "catalog": catalog, "registrationkey": key}
        for attempt in range(1, 6):
            self._left -= 1
            self.used += 1
            try:
                response = http.post(URL, json=body)
                if response.status_code == 200:
                    break
                problem = f"HTTP {response.status_code}"
            except httpx.TransportError as error:
                problem = type(error).__name__
            if attempt == 5 or self._left <= 0:
                raise RuntimeError(f"BLS did not answer after {attempt} attempts ({problem})")
            self._sleep(5.0 * 2**attempt)
        answer = response.json()
        said = "; ".join(answer.get("message") or []).replace(key, "[key]")
        if answer.get("status") != "REQUEST_SUCCEEDED":
            if "daily threshold" in said.lower():  # that message repeats the key
                raise DayIsUsedUp("BLS allows no more requests today")
            raise RuntimeError(f"BLS refused a request: {said[:300]}")
        if "year range has been reduced" in said.lower():
            raise RuntimeError(f"BLS cut the years {first}-{last} short: {said[:300]}")
        return json.loads(json.dumps(answer).replace(key, "[key]"))

    def _keep(self, conn: Connection[Any], answer: dict[str, Any], what: str, first: int, last: int, series: list[str]) -> Any:
        """Keep the answer as a file, packed the same way each time, and register it."""
        content = gzip.compress(json.dumps(answer, sort_keys=True, separators=(",", ":")).encode(), mtime=0)
        checksum = sha256(content).hexdigest()
        name = f"{what}-{sha256(' '.join(series).encode()).hexdigest()[:16]}"
        path = retain_downloaded_bytes(content, checksum, retained_path(data_root() / "bls" / "laus" / str(first) / f"{name}.json.gz", checksum))
        return register_artifact(SOURCE_ID, URL, str(path), f"laus:{first}-{last}:{name}", checksum_sha256=checksum, bytes_downloaded=len(content),
                                 content_type="application/gzip", metadata={"first_year": first, "last_year": last, "series": series}, conn=conn)["artifact_id"]

    def _find_areas(self, http: httpx.Client, kind: Kind) -> None:
        with connect() as conn:
            wanted = candidates(conn, kind.name)
            known = {r["area_code"] for r in conn.execute(
                "SELECT area_code FROM fact.local_unemployment_area WHERE kind = %s AND (published OR checked_at > now() - make_interval(days => %s))", (kind.name, OLDER_DAYS))}
        if not wanted:
            raise RuntimeError(f"core.geography holds no area of kind {kind.name}; run load-boundaries --package core first")
        todo = [code for code in wanted if code not in known]
        for number, batch in enumerate(_batches(todo, SERIES_PER_REQUEST)):
            self._report(f"{kind.name}: asking which areas are published, {number * SERIES_PER_REQUEST:,} of {len(todo):,}")
            series = [series_id(code, 3, False) for code in batch]
            answer = self._ask(http, series, self.this_year - 1, self.this_year, catalog=True)
            _, absent = read_answer(answer, series)
            names = {s["seriesID"]: (s.get("catalog") or {}).get("area") for s in answer["Results"]["series"]}
            with connect() as conn:
                artifact = self._keep(conn, answer, f"{kind.name}-areas", self.this_year - 1, self.this_year, series)
                with conn.cursor() as cur:
                    cur.executemany(
                        """INSERT INTO fact.local_unemployment_area (area_code, kind, geoid, name, published, source_artifact_id) VALUES (%s, %s, %s, %s, %s, %s)
                           ON CONFLICT (area_code) DO UPDATE SET name = excluded.name, published = excluded.published, checked_at = now(), source_artifact_id = excluded.source_artifact_id""",
                        [(code, kind.name, wanted[code], names[one], one not in absent, artifact) for code, one in zip(batch, series, strict=True)])

    def _due(self, conn: Connection[Any], kind: Kind, adjusted: bool, first: int) -> list[str]:
        days = CURRENT_DAYS if first + YEARS_PER_REQUEST > self.this_year else OLDER_DAYS
        return [r["area_code"] for r in conn.execute(
            """SELECT a.area_code FROM fact.local_unemployment_area a LEFT JOIN fact.local_unemployment_window w
                 ON w.area_code = a.area_code AND w.seasonally_adjusted = %s AND w.first_year = %s
               WHERE a.kind = %s AND a.published AND (w.loaded_at IS NULL OR w.loaded_at < now() - make_interval(days => %s)) ORDER BY 1""", (adjusted, first, kind.name, days))]

    def _load(self, http: httpx.Client, kind: Kind, adjusted: bool, first: int) -> int:
        measures = kind.measures[adjusted]
        last = min(first + YEARS_PER_REQUEST - 1, self.this_year)
        with connect() as conn:
            due = self._due(conn, kind, adjusted, first)
        stored = 0
        size = SERIES_PER_REQUEST // len(measures)
        for number, batch in enumerate(_batches(due, size)):
            self._report(f"{kind.name}, {first}-{last}{', seasonally adjusted' if adjusted else ''}: {number * size:,} of {len(due):,} areas")
            series = [series_id(code, m, adjusted) for code in batch for m in measures]
            answer = self._ask(http, series, first, last, catalog=False)
            rows, absent = read_answer(answer, series)
            self._note_gaps(batch, adjusted, absent)
            stored += self._store(answer, series, batch, adjusted, first, last, rows, kind)
        return stored

    def _note_gaps(self, batch: list[str], adjusted: bool, absent: set[str]) -> None:
        """Puerto Rico has no shares of the population, and may lack seasonal adjustment; any other missing series stops the load."""
        for code in batch:
            gone = {int(name[-2:]) for name in absent if name[3:-2] == code}
            main = gone & _MAIN
            if main and not (adjusted and main == _MAIN):
                raise ValueError(f"BLS lists {code} but not its {', '.join(MEASURES[m] for m in sorted(main))}")
            if gone:
                self.gaps[f"{code}{' seasonally adjusted' if adjusted else ''}"] = "nothing" if main else "no " + ", ".join(MEASURES[m] for m in sorted(gone))

    def _store(self, answer: dict[str, Any], series: list[str], batch: list[str], adjusted: bool, first: int, last: int, rows: list[Row], kind: Kind) -> int:
        """Replace these areas and years in one transaction, and read them back before it ends."""
        per_area = dict.fromkeys(batch, 0)
        for row in rows:
            if not first <= row[2] <= last:
                raise ValueError(f"BLS answered {row[2]} when asked for {first}-{last}")
            per_area[row[0]] += 1
        where = "area_code = ANY(%s) AND seasonally_adjusted = %s AND year BETWEEN %s AND %s"
        with connect() as conn:
            artifact = self._keep(conn, answer, f"{kind.name}{'-adjusted' if adjusted else ''}", first, last, series)
            conn.execute(f"DELETE FROM fact.local_unemployment WHERE {where}", (batch, adjusted, first, last))
            with conn.cursor() as cur:
                with cur.copy(f"COPY fact.local_unemployment ({', '.join(_COLUMNS)}) FROM STDIN") as copy:
                    for row in rows:
                        copy.write_row(row)
                held = [tuple(r[c] for c in _COLUMNS) for r in cur.execute(f"SELECT {', '.join(_COLUMNS)} FROM fact.local_unemployment WHERE {where}", (batch, adjusted, first, last))]
                if sorted(held, key=lambda r: r[:4]) != rows:
                    raise RuntimeError("the stored figures differ from the answer; nothing was changed")
                cur.executemany(
                    """INSERT INTO fact.local_unemployment_window (area_code, seasonally_adjusted, first_year, row_count, source_artifact_id) VALUES (%s, %s, %s, %s, %s)
                       ON CONFLICT (area_code, seasonally_adjusted, first_year) DO UPDATE SET row_count = excluded.row_count, loaded_at = now(), source_artifact_id = excluded.source_artifact_id""",
                    [(code, adjusted, first, n, artifact) for code, n in per_area.items()])
        return len(rows)

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        rows, stopped = 0, None
        http = self._http or client()
        try:
            for kind in self.kinds:
                self._find_areas(http, kind)
                for first in windows(kind, self.this_year):
                    for adjusted in kind.measures:
                        rows += self._load(http, kind, adjusted, first)
        except DayIsUsedUp as reason:
            stopped = str(reason)
        finally:
            if self._http is None:
                http.close()
        run.record_count = rows
        if stopped:
            run.mark_partial()
        run.record_target("fact.local_unemployment", inserted=rows, status="partial" if stopped else "succeeded")
        with connect() as conn:
            areas = {r["kind"]: {"published": r["yes"], "not_published": r["no"]} for r in conn.execute(
                "SELECT kind, count(*) FILTER (WHERE published) AS yes, count(*) FILTER (WHERE NOT published) AS no FROM fact.local_unemployment_area GROUP BY 1 ORDER BY 1")}
        self.result = {"requests": self.used, "rows": rows, "areas": areas, "finished": stopped is None}
        if self.gaps:
            self.result["not_published"] = self.gaps
        if stopped:
            self.result["stopped"] = f"{stopped}; run the same command again tomorrow, it goes on from here"
        return ctx
