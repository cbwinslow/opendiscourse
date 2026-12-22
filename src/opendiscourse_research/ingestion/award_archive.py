"""Load every federal award of a fiscal year from USAspending's yearly files into ``fact.federal_award_year``.

The files hold one line per transaction. Rows here are one award in one fiscal year: amounts are summed,
and descriptive fields come from the award's latest transaction in that year. ``award_fields`` says where each
published column goes; details of a recipient are kept once per year, and code names once. Recipients are linked to
organizations only by their official UEI. Payments the publisher reports for many people at once have no
UEI and stay unlinked. DuckDB reads and sums the files on disk, so a year does not have to fit in memory.
"""

from __future__ import annotations

import csv
import io
import shutil
import zipfile
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from ..artifact_storage import retained_path
from ..capacity import GiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers import usaspending_archive as provider
from ..providers.usaspending_geography import AWARD_GROUPS
from ..repositories import federal_award_year as repo
from ..repositories.artifacts import get_current_artifact
from ..repositories.legislation import register_artifact
from . import award_fields as fields
from .base import IngestionRun
from .connector import ConnectorContext

SOURCE_ID = "usaspending.awards"
_PLACE = "prime_award_transaction_place_of_performance"
_RECIPIENT = "prime_award_transaction_recipient"
_COMMON = {
    "recipient_uei": "recipient_uei", "parent_uei": "recipient_parent_uei", "recipient_name": "recipient_name",
    "recipient_state": f"{_RECIPIENT}_state_fips_code", "recipient_county": f"{_RECIPIENT}_county_fips_code",
    "recipient_cd": f"{_RECIPIENT}_cd_current", "place_state": f"{_PLACE}_state_fips_code",
    "place_county": f"{_PLACE}_county_fips_code", "place_cd": f"{_PLACE}_cd_current",
    "place_country_code": "primary_place_of_performance_country_code",
    "agency_code": "awarding_agency_code", "agency_name": "awarding_agency_name",
    "sub_agency_code": "awarding_sub_agency_code", "sub_agency_name": "awarding_sub_agency_name",
    "description": "transaction_description", "action_date": "action_date", "amount": "federal_action_obligation",
}
COLUMNS: dict[str, dict[str, str]] = {
    "contracts": {
        **_COMMON, "txn": "contract_transaction_unique_key", "award_key": "contract_award_unique_key",
        "award_id": "award_id_piid", "type_code": "award_type_code", "idv_code": "idv_type_code",
        "program_code": "naics_code", "product_code": "product_or_service_code", "competition_code": "extent_competed_code",
    },
    "assistance": {
        **_COMMON, "txn": "assistance_transaction_unique_key", "award_key": "assistance_award_unique_key",
        "award_id": "award_id_fain", "type_code": "assistance_type_code", "program_code": "cfda_number",
        "loan": "face_value_of_loan",
    },
}
_ABSENT = {"idv_code", "product_code", "competition_code", "loan"}
_FIELD_NAMES = {"type_code": "award_type_code"}  # database name where it differs from the name used while summing


def _county(state: str, county: str) -> str:
    """Five-digit county code. Some rows are published as state plus an unpadded decimal, such as ``2273.0``."""
    part = f"lpad(regexp_replace(substr({county}, 3), '\\.0$', ''), 3, '0')"
    return f"CASE WHEN length({county}) > 2 AND left({county}, 2) = {state} THEN {state} || {part} END"


def _district(state: str, code: str) -> str:
    """State code plus district number, as the Census Bureau writes it; 90 means more than one district."""
    return f"CASE WHEN {code} SIMILAR TO '[A-Z]{{2}}-[0-9]{{2}}' AND right({code}, 2) <> '90' THEN {state} || right({code}, 2) END"


def _group_sql(family: str) -> str:
    if family == "contracts":
        return "CASE WHEN type_code IS NULL AND idv_code IS NOT NULL THEN 'contract_vehicles' ELSE 'contracts' END"
    cases = " ".join(
        f"WHEN type_code IN ({', '.join(repr(c) for c in codes)}) THEN '{group}'"
        for group, codes in AWARD_GROUPS.items() if group != "contracts"
    )
    return f"CASE {cases} ELSE 'unspecified' END"  # the publisher files some rows with type -1


def _header(zipped: zipfile.ZipFile, member: str) -> list[str]:
    with zipped.open(member) as source:
        return next(csv.reader(io.TextIOWrapper(source, "utf-8-sig", newline="")))


def _selection(family: str, header: list[str]) -> str:
    """Select list that turns one published file into the ``txn`` table: every stored column under its database name."""
    def text(source: str) -> str:
        return f'nullif(trim("{source}"), \'\')'

    names = COLUMNS[family]
    parts = [f"{text(source)} AS {name}" for name, source in names.items()]
    parts += [f"NULL::VARCHAR AS {name}" for name in sorted(_ABSENT - names.keys())]
    own = {fields.column_name(source): source for source in fields.EXTRA[family]}
    parts += [f"{text(own[name]) if name in own else 'NULL::VARCHAR'} AS {name}" for name in fields.stored_columns()]
    for name in fields.RECIPIENT:
        zips = [c for c in ("recipient_zip_4_code", "recipient_zip_code") if c in header]
        source = (zips or [None])[0] if name == "recipient_zip" else name if name in header else None
        parts.append(f"{text(source) if source else 'NULL::VARCHAR'} AS r_{name}")
    for label in fields.LABELS[family].values():
        parts.append(f'{text(label)} AS "l_{label}"')
    flags = [c for c in header if c in fields.FLAGS]
    listed = ", ".join(f"CASE WHEN \"{c}\" = 't' THEN '{c}' END" for c in flags) or "NULL"
    parts.append(f"array_to_string(list_filter([{listed}], v -> v IS NOT NULL), '|') AS r_kinds" if flags else "NULL::VARCHAR AS r_kinds")
    officers = ", ".join(
        f"{{'name': {text(f'highly_compensated_officer_{n}_name')}, 'amount': {text(f'highly_compensated_officer_{n}_amount')}}}" for n in range(1, 6)
    )
    parts.append(f"nullif(to_json(list_filter([{officers}], v -> v.name IS NOT NULL))::VARCHAR, '[]') AS r_officers")
    return ", ".join(parts)


def _typed(name: str, kind: str, expression: str) -> str:
    duck = {"numeric(20,2)": "DECIMAL(20,2)", "date": "TIMESTAMP", "timestamptz": "TIMESTAMP", "integer": "INTEGER"}.get(kind)
    if duck is None:
        return expression
    cast = f"try_cast({expression} AS {duck})"
    return f"{cast}::DATE" if kind == "date" else cast


LINES_PER_BATCH = 3_000_000


def summarise(archive: Path, family: str, work: Path, *, report: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    """Sum a yearly file to one line per award.

    Writes ``awards.csv``, ``recipients.csv`` and ``codes.csv`` in ``work`` and returns control totals, any columns
    the publisher added, and how many values could not be read as the number or date they should be.
    """
    names, stored = COLUMNS[family], fields.stored_columns()
    db = duckdb.connect(str(work / "awards.duckdb"))
    try:
        db.execute("SET memory_limit = '4GB'")
        db.execute("SET threads = 3")
        db.execute("SET preserve_insertion_order = false")
        db.execute(f"SET temp_directory = '{work / 'spill'}'")
        with zipfile.ZipFile(archive) as zipped:
            members = sorted(m for m in zipped.namelist() if m.endswith(".csv"))
            if not members:
                raise ValueError(f"{archive.name} holds no CSV files")
            header = _header(zipped, members[0])
            changed = fields.classify(header, family, set(names.values()))
            if changed["gone"]:
                raise ValueError(f"{archive.name}: the publisher no longer provides {', '.join(changed['gone'])}; update award_fields.py")
            if changed["new"]:
                report(f"new columns not stored yet: {', '.join(changed['new'])}")
            selection = _selection(family, header)
            for number, member in enumerate(members):
                report(f"reading {member} ({number + 1} of {len(members)})")
                part = work / "part.csv"
                with zipped.open(member) as source, part.open("wb") as out:
                    shutil.copyfileobj(source, out, 1 << 20)
                start = "CREATE TABLE txn AS" if number == 0 else "INSERT INTO txn BY NAME"
                db.execute(
                    f"{start} SELECT {selection} FROM read_csv(?, all_varchar = true, header = true, delim = ',', "
                    "quote = '\"', escape = '\"', max_line_size = 10000000)",
                    [str(part)],
                )
                part.unlink()
        checks = db.execute(
            "SELECT count(*), count(DISTINCT txn), count(*) FILTER (award_key IS NULL), sum(amount::DECIMAL(20,2)) FROM txn"
        ).fetchone()
        assert checks is not None
        if not checks[0] or checks[0] != checks[1] or checks[2]:
            raise ValueError(f"{archive.name}: {checks[0]} lines, {checks[1]} distinct transactions, {checks[2]} without an award")
        typed = {name: kind for name, kind in stored.items() if kind != "text"}
        lost = db.execute("SELECT " + ", ".join(f"count({n}) - count({_typed(n, k, n)})" for n, k in typed.items()) + " FROM txn").fetchone()
        assert lost is not None
        unreadable = {name: count for name, count in zip(typed, lost, strict=True) if count}
        report("adding up awards")
        summed = {fields.column_name(c) for c in fields.SUMMED}
        sums = "".join(f", sum({_typed(n, stored[n], n)}) AS {n}" for n in stored if n in summed)
        extra = []
        for name, kind in stored.items():
            if name in summed:
                extra.append(f"t.{name}")
            elif name == "prime_award_base_transaction_description":  # kept only where it says something else
                extra.append(f"CASE WHEN l.{name} IS DISTINCT FROM l.description THEN l.{name} END AS {name}")
            else:
                extra.append(f"{_typed(name, kind, f'l.{name}')} AS {name}")
        newest = "max_by(txn, (coalesce(action_date, ''), txn))"
        # Awards are summed in batches, each small enough for the memory limit even in the largest years.
        batches = 1 + checks[0] // LINES_PER_BATCH
        for number in range(batches):
            if batches > 1:
                report(f"adding up awards, batch {number + 1} of {batches}")
            batch = f"hash(award_key) % {batches} = {number}"
            start = "CREATE TABLE award AS" if number == 0 else "INSERT INTO award"
            db.execute(
                f"""
                {start}
                WITH total AS (
                    SELECT award_key, {newest} AS newest, sum(coalesce(amount::DECIMAL(20,2), 0)) AS obligated,
                           sum(loan::DECIMAL(20,2)) AS loan_value, count(*) AS transactions, min(action_date::DATE) AS first_date,
                           max(action_date::DATE) AS last_date{sums}
                    FROM txn WHERE {batch} GROUP BY award_key
                )
                SELECT l.award_key, {_group_sql(family)} AS award_group, coalesce(type_code, idv_code) AS type_code, award_id, recipient_uei,
                       parent_uei, recipient_name, {_county('recipient_state', 'recipient_county')} AS recipient_county,
                       {_district('recipient_state', 'recipient_cd')} AS recipient_district, place_state,
                       {_county('place_state', 'place_county')} AS place_county,
                       {_district('place_state', 'place_cd')} AS place_district, place_country_code,
                       coalesce(agency_code, '') AS agency_code, coalesce(sub_agency_code, '') AS sub_agency_code,
                       program_code, product_code, competition_code, description,
                       t.obligated, t.loan_value, t.transactions, t.first_date, t.last_date, {', '.join(extra)}
                FROM txn l JOIN total t ON t.newest = l.txn
                WHERE hash(l.award_key) % {batches} = {number}
                """
            )
        agencies = db.execute(
            "SELECT coalesce(agency_code, ''), coalesce(sub_agency_code, ''), max(agency_name), max(sub_agency_name) FROM txn GROUP BY 1, 2"
        ).fetchall()
        count = db.execute("SELECT count(*) FROM award").fetchone()
        assert count is not None
        layout = "(HEADER false, DELIMITER ',', QUOTE '\"', ESCAPE '\"', NULL '')"
        db.execute(f"COPY award TO '{work / 'awards.csv'}' {layout}")
        details = ", ".join(f"l.r_{name}" for name in fields.RECIPIENT)
        db.execute(
            f"COPY (WITH pick AS (SELECT {newest} AS newest FROM txn WHERE recipient_uei IS NOT NULL GROUP BY recipient_uei) "
            f"SELECT l.recipient_uei, {details}, {_county('l.recipient_state', 'l.recipient_county')}, l.r_kinds, l.r_officers "
            f"FROM txn l JOIN pick ON pick.newest = l.txn) TO '{work / 'recipients.csv'}' {layout}"
        )
        alias = {source: name for name, source in names.items()}
        pairs = [(alias.get(code, fields.column_name(code)), label) for code, label in fields.LABELS[family].items()]
        pairs = [("type_code" if name == "idv_code" else name, name, label) for name, label in pairs]
        db.execute("CREATE TABLE code (field VARCHAR, code VARCHAR, label VARCHAR)")
        for field, name, label in pairs:
            kind = "CASE WHEN type_code IS NULL THEN 'award_type_code_vehicle' END" if name == "idv_code" else f"'{_FIELD_NAMES.get(field, field)}'"
            db.execute(
                f"INSERT INTO code SELECT {kind}, {name}, max(\"l_{label}\") FROM txn "
                f"WHERE {name} IS NOT NULL AND \"l_{label}\" IS NOT NULL{' AND type_code IS NULL' if name == 'idv_code' else ''} GROUP BY ALL"
            )
        db.execute(f"COPY code TO '{work / 'codes.csv'}' {layout}")
        return {
            "transactions": checks[0], "obligated": Decimal(checks[3] or 0), "awards": count[0], "agencies": agencies,
            "new_columns": changed["new"], "unreadable_values": unreadable,
        }
    finally:
        db.close()


class AwardArchiveConnector:
    """10-stage Connector for one fiscal year of contracts or assistance."""

    source_id = SOURCE_ID

    def __init__(
        self, *, fiscal_year: int, family: str, retain_dir: Path | None = None, report: Callable[[str], None] | None = None,
    ) -> None:
        if family not in provider.FAMILIES:
            raise ValueError(f"family must be one of {provider.FAMILIES}")
        if fiscal_year < provider.FIRST_YEAR:
            raise ValueError(f"the publisher's yearly files start with fiscal {provider.FIRST_YEAR}")
        self.year, self.family = fiscal_year, family
        self.retain_dir = retain_dir or (Path(settings.data_root) / "usaspending" / "award_archive" / str(fiscal_year))
        self._report = report or (lambda text: None)
        self._file: provider.ArchiveFile | None = None
        self._path: Path | None = None
        self._checksum = ""
        self._artifact_id = ""
        self._summary: dict[str, Any] = {}
        self._run: IngestionRun | None = None
        self.result: dict[str, Any] = {}

    @property
    def _work(self) -> Path:
        return self.retain_dir / f".work-{self.family}"

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        self._file = provider.find(self.year, self.family)
        ctx.artifact_urls = (self._file.url,)
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._file is not None
        preview = storage_preview(
            [RemoteObject(url=self._file.url, bytes=self._file.bytes)],
            raw_path=self.retain_dir, stage_multiplier=8.0, database_multiplier=2.0, reserve_bytes=20 * GiB,
        )
        if not preview["approved"]:
            raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._file is not None
        existing = get_current_artifact(self._file.name, dataset_id=SOURCE_ID)
        if existing is not None:
            self._path, self._checksum = Path(existing["local_path"]), existing["checksum_sha256"]
            if not self._path.is_file() or self._path.stat().st_size != self._file.bytes:
                raise RuntimeError(f"retained award file is missing or changed: {self._path}")
        else:
            self._report(f"downloading {self._file.name} ({self._file.bytes / 1e9:.1f} GB)")
            tmp = self.retain_dir / f"{self._file.name}.part"
            self._checksum = provider.download(self._file, tmp)
            self._path = retained_path(self.retain_dir / self._file.name, self._checksum)
            tmp.replace(self._path)
        ctx.checksums = (self._checksum,)
        return ctx

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._file is not None
        reg = register_artifact(
            SOURCE_ID, self._file.url, str(self._path), self._file.name, status="downloaded", checksum_sha256=self._checksum,
            bytes_downloaded=self._file.bytes, content_type="application/zip",
            metadata={"fiscal_year": self.year, "family": self.family, "publisher_updated": self._file.updated},
        )
        self._artifact_id = str(reg["artifact_id"]) if isinstance(reg, dict) else str(reg)
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._path is not None
        with connect() as conn:
            loaded = repo.loaded_awards(conn, self.year, self.family, self._artifact_id)
        if loaded:
            self.result = {"fiscal_year": self.year, "family": self.family, "awards": loaded, "already_loaded": True}
            return ctx
        shutil.rmtree(self._work, ignore_errors=True)  # only this loader's own scratch files
        self._work.mkdir(parents=True)
        self._summary = summarise(self._path, self.family, self._work, report=self._report)
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        self._run = IngestionRun(SOURCE_ID, mode="backfill", parameters={"fiscal_year": self.year, "family": self.family})
        self._run.__enter__()
        if self.result:
            return ctx
        self._report("saving to the database")
        with connect() as conn:
            saved = repo.replace_year(conn, self.year, self.family, self._work, self._summary["agencies"], self._artifact_id)
            expected = (self._summary["awards"], self._summary["transactions"], self._summary["obligated"])
            if (saved["awards"], saved["transactions"], saved["obligated"]) != expected:
                raise RuntimeError(f"saved totals {saved} differ from the file's {expected}; nothing was changed")
            conn.commit()
        self.result = {
            "fiscal_year": self.year, "family": self.family, "artifact_id": self._artifact_id, **saved,
            "new_columns": self._summary["new_columns"], "unreadable_values": self._summary["unreadable_values"],
        }
        self._run.record_count = saved["awards"]
        self._run.record_target(
            "fact.federal_award_year", f"fiscal_year={self.year} family={self.family}",
            parsed=saved["transactions"], inserted=saved["awards"], existing=0,
        )
        return ctx

    def checkpoint(self, ctx: ConnectorContext) -> ConnectorContext:
        shutil.rmtree(self._work, ignore_errors=True)
        if self._run is None:
            return ctx
        if ctx.error or not self.result:
            exc = RuntimeError(ctx.error or "interrupted before publish finished")
            self._run.__exit__(type(exc), exc, None)
        else:
            self._run.__exit__(None, None, None)
        self._run = None
        return ctx
