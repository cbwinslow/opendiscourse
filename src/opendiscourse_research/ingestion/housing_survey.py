"""American Housing Survey: every home, person, move, mortgage and project, 1973 onward, as published.

One year at a time, national and metropolitan samples. Codes keep their printed text without the publisher's
quote marks, numbers become numbers, and blanks (a space, a zero byte or a lone dot) become NULL. Every record is
read back and compared with the file before the year is committed. Until 1995 (1996 for metropolitan) each file is
one row per home with its people in numbered columns; later years have separate files per kind of record.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable, Iterator
from decimal import Decimal, InvalidOperation
from hashlib import md5
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from psycopg import Connection

from ..db import connect
from ..files import DamagedFileError, Member, members
from ..repositories.artifacts import current_artifacts
from ..spans import traced
from .census_files import CensusFilesConnector, IncompleteCoverageError, products
from .connector import BaseConnector, ConnectorContext, run_connector

PRODUCT = products()["american_housing_survey"]
YEARS = PRODUCT.years
_PLAIN = re.compile(r"-?(0|[1-9]\d*)(\.\d+)?")
_OLD_NAME = re.compile(r"ahs\d{4}[nm]")
_SEP, _NULL, _HALF = "\x1f", "\x1e", "\x1d"
#: How the database prints a stored record for comparison with the file.
_STORED = f"""
    SELECT record_number, control, md5(array_to_string(codes, '{_SEP}', '{_NULL}') || '{_HALF}' || array_to_string(numbers, '{_SEP}', '{_NULL}')) AS digest
    FROM fact.ahs_record WHERE survey_year = %s AND sample = %s AND record_type = %s ORDER BY record_number
"""


def _version(name: str) -> tuple[int, ...]:
    found = re.search(r" v(\d+)\.(\d+)", name)
    return tuple(int(n) for n in found.groups()) if found else (0, 0)


def kept_files(year: int) -> dict[str, dict[str, Any]]:
    """The newest retained CSV archive of each sample the publisher released for ``year``."""
    names = {unquote(row["remote_url"]).rsplit("/", 1)[1]: row for row in current_artifacts(PRODUCT.dataset).values() if "/ahs/" in row["remote_url"]}
    chosen = {}
    for folder in PRODUCT.folders_for(year):
        pattern = folder["expect"][0]
        found = [n for n, row in names.items() if re.fullmatch(pattern, n) and row["local_path"] and Path(row["local_path"]).is_file()]
        if found:
            chosen["national" if "National" in pattern else "metropolitan"] = names[max(found, key=_version)]
    return chosen


def record_type(member: str) -> str:
    """Kind of record a CSV holds; the single file of the early years has one row per home."""
    stem = member.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
    return "household" if _OLD_NAME.fullmatch(stem) else stem


def _number(text: str) -> str | None:
    """The number as PostgreSQL prints it, or None for a blank."""
    value = text.strip()
    if value in ("", "."):
        return None
    if _PLAIN.fullmatch(value) and value != "-0":
        return value
    try:
        plain = format(Decimal(value), "f")
    except InvalidOperation:
        raise DamagedFileError(f"{text!r} is not a number") from None
    return plain.lstrip("-") if Decimal(value) == 0 else plain


def _code(text: str) -> str | None:
    """The code between the publisher's quote marks, or None when only spaces or zero bytes are there."""
    if len(text) < 2 or text[0] != "'" or text[-1] != "'":
        if text.strip() == "":
            return None
        raise DamagedFileError(f"{text!r} is not a quoted code")
    value = text[1:-1]
    return value if value.strip(" \0") else None


class _Remember(dict[str, str | None]):
    """Clean each distinct printed value once; survey files repeat the same few thousand."""

    def __init__(self, clean: Callable[[str], str | None]) -> None:
        super().__init__()
        self._clean = clean

    def __missing__(self, text: str) -> str | None:
        value = self._clean(text)
        if len(self) < 1_000_000:
            self[text] = value
        return value


class PublishedRecords:
    """The records of one CSV, with its columns sorted into codes and numbers."""

    def __init__(self, member: Member) -> None:
        self.member = member
        with member.open() as raw:
            rows = self._rows(raw)
            self.header = [name.strip().upper() for name in next(rows, [])]
            first = next(rows, None)
        if not self.header or len(set(self.header)) != len(self.header) or not all(self.header):
            raise DamagedFileError(f"{member.name}: blank or repeated column name")
        if "CONTROL" not in self.header or first is None:
            raise DamagedFileError(f"{member.name}: no CONTROL column or no records")
        #: The publisher quotes every value of a code column, blanks included, so one record settles the kind.
        self.codes = [n for n, text in enumerate(first) if text.startswith("'")]
        self.numbers = [n for n in range(len(self.header)) if n not in set(self.codes)]

    @staticmethod
    def _rows(raw: Any) -> Iterator[list[str]]:
        return csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""))

    def columns(self) -> Iterator[tuple[str, str, int, int]]:
        """(name, kind, place in its list, place in the file), counted from 1."""
        for kind, places in (("code", self.codes), ("number", self.numbers)):
            for place, n in enumerate(places, start=1):
                yield self.header[n], kind, place, n + 1

    def __iter__(self) -> Iterator[tuple[str, list[str | None], list[str | None]]]:
        code, number = _Remember(_code), _Remember(_number)
        control, width = self.header.index("CONTROL"), len(self.header)
        with self.member.open() as raw:
            rows = self._rows(raw)
            next(rows)
            for line, row in enumerate(rows, start=2):
                if len(row) != width:
                    raise DamagedFileError(f"{self.member.name} line {line}: {len(row)} values for {width} columns")
                try:
                    codes, numbers = [code[row[n]] for n in self.codes], [number[row[n]] for n in self.numbers]
                except DamagedFileError as exc:
                    raise DamagedFileError(f"{self.member.name} line {line}: {exc}") from exc
                key = row[control].strip("' ")
                if not key:
                    raise DamagedFileError(f"{self.member.name} line {line}: no CONTROL number")
                yield key, codes, numbers


def _digest(codes: list[str | None], numbers: list[str | None]) -> str:
    joined = _HALF.join(_SEP.join(_NULL if v is None else v for v in values) for values in (codes, numbers))
    return md5(joined.encode(), usedforsecurity=False).hexdigest()


@traced()
def load_member(conn: Connection[Any], member: Member, year: int, sample: str, artifact_id: str) -> tuple[str, int]:
    """Load one CSV and prove that every record in the database equals the file."""
    kind, published = record_type(member.name), PublishedRecords(member)
    conn.execute(
        "INSERT INTO fact.ahs_file (survey_year, sample, record_type, source_member, record_count, source_artifact_id) VALUES (%s, %s, %s, %s, 0, %s)",
        (year, sample, kind, member.name, artifact_id),
    )
    expected: list[tuple[str, str]] = []
    with conn.cursor() as cur:
        with cur.copy("COPY fact.ahs_column (survey_year, sample, record_type, column_name, value_kind, list_position, file_position) FROM STDIN") as copy:
            for column in published.columns():
                copy.write_row((year, sample, kind, *column))
        with cur.copy("COPY fact.ahs_record (survey_year, sample, record_type, record_number, control, codes, numbers) FROM STDIN") as copy:
            for number, (control, codes, numbers) in enumerate(published, start=1):
                expected.append((control, _digest(codes, numbers)))
                copy.write_row((year, sample, kind, number, control, codes, "{" + ",".join(v or "NULL" for v in numbers) + "}"))
    stored = conn.execute(_STORED, (year, sample, kind)).fetchall()
    if [(row["control"], row["digest"]) for row in stored] != expected:
        raise RuntimeError(f"{year} {sample} {member.name}: stored records differ from the file; nothing was changed")
    conn.execute(
        "UPDATE fact.ahs_file SET record_count = %s WHERE survey_year = %s AND sample = %s AND record_type = %s", (len(expected), year, sample, kind)
    )
    return kind, len(expected)


class HousingSurveyConnector(BaseConnector):
    """Load one survey year; a year already loaded from the same files is left alone unless ``reload``."""

    source_id = PRODUCT.dataset

    def __init__(self, year: int, *, reload: bool = False, download: Callable[[int], None] | None = None, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        if year not in YEARS:
            raise ValueError(f"no American Housing Survey was published for {year}")
        self.year, self.reload = year, reload
        self._report = report or (lambda text: None)
        self._download = download or (lambda year: run_connector(CensusFilesConnector(PRODUCT, year, report=self._report)) and None)
        self.kept: dict[str, dict[str, Any]] = {}

    def run_parameters(self) -> dict[str, Any]:
        return {"survey_year": self.year, "product": PRODUCT.name}

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        """Use the retained files; fetch the year (behind the capacity gate) when a sample is missing."""
        wanted = len(PRODUCT.folders_for(self.year))
        self.kept = kept_files(self.year)
        if len(self.kept) < wanted:
            self._download(self.year)
            self.kept = kept_files(self.year)
        if len(self.kept) < wanted:
            raise IncompleteCoverageError(f"{self.year}: {wanted} samples were published, only {sorted(self.kept) or 'none'} kept")
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        sources = {(sample, str(row["artifact_id"])) for sample, row in self.kept.items()}
        with connect() as conn:
            held = conn.execute("SELECT DISTINCT sample, source_artifact_id::text AS id FROM fact.ahs_file WHERE survey_year = %s", (self.year,)).fetchall()
            if not self.reload and {(row["sample"], row["id"]) for row in held} == sources:
                self.result = {"survey_year": self.year, "status": "already loaded"}
                return ctx
            conn.execute("DELETE FROM fact.ahs_file WHERE survey_year = %s", (self.year,))
            counts: dict[str, int] = {}
            for sample, row in sorted(self.kept.items()):
                found = members(Path(row["local_path"]), ".csv")
                if not found:
                    raise DamagedFileError(f"{row['remote_url']} holds no CSV")
                for member in found:
                    self._report(f"{self.year}: loading and checking {sample} {member.name}")
                    kind, count = load_member(conn, member, self.year, sample, str(row["artifact_id"]))
                    counts[f"{sample} {kind}"] = count
            conn.commit()
        for name, count in counts.items():
            run.record_target("fact.ahs_record", f"survey_year={self.year} {name}", parsed=count, inserted=count)
        run.record_count = sum(counts.values())
        self.result = {"survey_year": self.year, "status": "loaded", "every_value_matches_source": True, **counts}
        return ctx
