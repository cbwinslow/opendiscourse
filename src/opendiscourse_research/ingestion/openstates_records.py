"""Load records of the OpenStates copy that nothing else stores, from the monthly files we keep: offices, names, pages and contact offices of people.

Every kept month is read, oldest first, straight from its file (``pg_restore`` prints the rows; no database is made). A record is stored once and
stays when the publisher drops it: between July and December 2026 about a fifth of the offices got another number or went away. People are found by
OpenStates' number only. Where the publisher joined two people whom we keep apart, a record goes to the person its number named before, or to nobody.
Where the publisher no longer names a person, it stays with the one it named before.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from psycopg import sql

from ..db import connect
from ..feedback import spinner
from ..openstatessnapshot import checksum, pg_restore_executable
from ..repositories.artifacts import current_artifacts
from ..spans import span, traced
from .base import IngestionRun
from .openstates_audit import load_openstates_field_inventory, load_unlinked_tables

SOURCE_ID = "openstates.dump"
_COPY = re.compile(rb"^COPY (?:public\.)?\"?(\w+)\"? \((.*)\) FROM stdin;$")
Reader = Callable[[Path, Iterable[str]], Iterator[bytes]]


def _text(column: str) -> str:
    return f"NULLIF(s.{column}, '')"


def _dates(*columns: str) -> dict[str, str]:
    """A full day as a date; anything else as printed."""
    full = r"'^\d{4}-\d{2}-\d{2}$'"
    days = {c: f"CASE WHEN s.{c} ~ {full} THEN s.{c}::date END" for c in columns}
    return days | {c.replace("_date", "_printed"): f"CASE WHEN s.{c} !~ {full} THEN NULLIF(s.{c}, '') END" for c in columns}


#: Table in core -> the rows it takes and, for each column, the published value.
RECORDS: dict[str, tuple[str, dict[str, str]]] = {
    "openstates_membership": (
        "_os_opencivicdata_membership s LEFT JOIN _os_opencivicdata_organization o ON o.id = s.organization_id LEFT JOIN _os_opencivicdata_post p ON p.id = s.post_id",
        {
            "openstates_id": "s.id", "person_ocd_id": _text("person_id"), "person_name": _text("person_name"), "organization_ocd_id": "s.organization_id",
            "organization_name": "NULLIF(o.name, '')", "organization_type": "NULLIF(o.classification, '')", "jurisdiction_ocd_id": "NULLIF(o.jurisdiction_id, '')",
            "post_ocd_id": _text("post_id"), "post_label": "NULLIF(p.label, '')", "post_role": "NULLIF(p.role, '')", "division_ocd_id": "NULLIF(p.division_id, '')",
            "role": _text("role"), **_dates("start_date", "end_date"), "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)",
            "publisher_created_at": "s.created_at::timestamptz", "publisher_updated_at": "s.updated_at::timestamptz",
        },
    ),
    "openstates_person_name": (
        "_os_opencivicdata_personname s",
        {"openstates_id": "s.id", "person_ocd_id": _text("person_id"), "name": "s.name", "note": _text("note"), **_dates("start_date", "end_date")},
    ),
    "openstates_person_link": ("_os_opencivicdata_personlink s", {"openstates_id": "s.id", "person_ocd_id": _text("person_id"), "url": "s.url", "note": _text("note")}),
    "openstates_person_source": ("_os_opencivicdata_personsource s", {"openstates_id": "s.id", "person_ocd_id": _text("person_id"), "url": "s.url", "note": _text("note")}),
    "openstates_person_office": (
        "_os_openstates_personoffice s",
        {"openstates_id": "s.id", "person_ocd_id": _text("person_id"), **{c: _text(c) for c in ("classification", "name", "address", "voice", "fax")}},
    ),
}
#: What is read from a file; the first of each table of RECORDS decides how many rows it must take.
TABLES = ("opencivicdata_membership", "opencivicdata_organization", "opencivicdata_post", "opencivicdata_personname", "opencivicdata_personlink",
          "opencivicdata_personsource", "openstates_personoffice")


def printed_rows(path: Path, tables: Iterable[str]) -> Iterator[bytes]:
    """The rows of some tables of a monthly file, as ``pg_restore`` prints them. An error of it stops the load."""
    chosen = [part for table in tables for part in ("-t", table)]
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        [pg_restore_executable(), "--data-only", *chosen, "-f", "-", str(path)], stdout=subprocess.PIPE, stderr=errors, bufsize=1 << 20
    ) as process:
        assert process.stdout is not None
        yield from process.stdout
        if process.wait():
            errors.seek(0)
            raise RuntimeError(f"pg_restore could not read {path.name}: {errors.read().decode(errors='replace').strip()[-400:]}")


def _take(cur: Any, lines: Iterator[bytes]) -> None:
    """Put the printed rows into temporary tables of text, one for each published table."""
    described = load_openstates_field_inventory() | load_unlinked_tables()[0]
    missing = set(TABLES)
    for line in lines:
        if not (head := _COPY.match(line.rstrip())):
            continue
        table = head[1].decode()
        columns = [name.strip().strip('"') for name in head[2].decode().split(",")]
        if table not in missing:
            raise ValueError(f"{table} is printed twice or was not asked for")
        if set(columns) != described[table]:
            raise ValueError(f"{table} has other columns than inventory/fields/openstates.dump.yaml: {', '.join(sorted(set(columns) ^ described[table]))}")
        missing.discard(table)
        name = sql.Identifier(f"_os_{table}")
        cur.execute(sql.SQL("CREATE TEMP TABLE {} ({}) ON COMMIT DROP").format(name, sql.SQL(", ").join(sql.SQL("{} text").format(sql.Identifier(c)) for c in columns)))
        with cur.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(name, sql.SQL(", ").join(map(sql.Identifier, columns)))) as copy:
            for row in lines:
                if row.rstrip(b"\r\n") == b"\\.":
                    break
                copy.write(row)
            else:
                raise ValueError(f"the rows of {table} break off")
        cur.execute(sql.SQL("ANALYZE {}").format(name))
    if missing:
        raise ValueError(f"the file has no rows of {', '.join(sorted(missing))}")


def _store(cur: Any, target: str, month: str, newest: bool, artifact_id: str) -> dict[str, int]:
    """Add the records of one month and prove that each is stored as it is published."""
    source, values = RECORDS[target]
    published = cur.execute(f"SELECT count(*) AS n FROM {source.split()[0]}").fetchone()["n"]
    names, chosen = ", ".join(values), ", ".join(values.values())
    if newest:
        change = ", ".join(f"{c} = EXCLUDED.{c}" for c in values if c != "openstates_id") + (
            ", former_person_ocd_id = CASE WHEN t.person_ocd_id IS DISTINCT FROM EXCLUDED.person_ocd_id THEN t.person_ocd_id ELSE t.former_person_ocd_id END"
            ", last_month = EXCLUDED.last_month, still_published = true, source_artifact_id = EXCLUDED.source_artifact_id")
    else:
        change = "first_month = LEAST(t.first_month, EXCLUDED.first_month)"
    added = cur.execute(
        f"WITH done AS (INSERT INTO core.{target} AS t ({names}, first_month, last_month, still_published, source_artifact_id) "
        f"SELECT {chosen}, %(month)s, %(month)s, %(newest)s, %(artifact)s FROM {source} "
        f"ON CONFLICT (openstates_id) DO UPDATE SET {change} RETURNING (xmax = 0) AS new) SELECT count(*) FILTER (WHERE new) AS new, count(*) AS taken FROM done",
        {"month": month, "newest": newest, "artifact": artifact_id},
    ).fetchone()
    if added["taken"] != published:
        raise ValueError(f"{target}: {published:,} records are published for {month}, {added['taken']:,} were taken")
    if newest:
        cur.execute(f"UPDATE core.{target} SET still_published = false WHERE still_published AND last_month < %s", (month,))
        wrong = cur.execute(f"SELECT count(*) AS n FROM (SELECT {chosen} FROM {source} EXCEPT SELECT {names} FROM core.{target} WHERE last_month = %s) x", (month,)).fetchone()["n"]
        if wrong:
            raise ValueError(f"{target}: {wrong:,} records of {month} are not stored as published")
    return {"published": published, "new": added["new"]}


def attach(cur: Any) -> dict[str, dict[str, int]]:
    """Point the records at our people, organizations and posts, by the publisher's numbers; also after people were added or merged."""
    for column, held in (("organization", "core.organization_identifier WHERE namespace = 'ocd'"), ("post", "core.post WHERE ocd_id IS NOT NULL")):
        number = "external_id" if column == "organization" else "ocd_id"
        cur.execute(
            f"UPDATE core.openstates_membership t SET {column}_id = h.{column}_id FROM (SELECT {number} AS ocd, {column}_id FROM {held}) h "
            f"WHERE h.ocd = t.{column}_ocd_id AND t.{column}_id IS DISTINCT FROM h.{column}_id")
    report = {}
    for target in RECORDS:
        cur.execute(
            f"""
            WITH owner AS (SELECT DISTINCT ON (external_id) external_id AS ocd, person_id FROM core.person_identifier
                           WHERE namespace IN ('openstates', 'ocd') AND external_id LIKE 'ocd-person/%%' ORDER BY external_id, namespace),
            undecided AS (SELECT DISTINCT subject AS ocd FROM ingest.identity_conflict WHERE dataset_id = %(source)s AND kind = 'multiple_owners' AND resolved_at IS NULL),
            begin AS (SELECT min(first_month) AS month FROM core.{target}),
            found AS (
              SELECT t.openstates_id, o.person_id FROM core.{target} t CROSS JOIN begin LEFT JOIN undecided u ON u.ocd = coalesce(t.person_ocd_id, t.former_person_ocd_id)
              LEFT JOIN owner o ON o.ocd = CASE WHEN u.ocd IS NULL THEN coalesce(t.person_ocd_id, t.former_person_ocd_id) WHEN t.first_month = begin.month THEN coalesce(t.former_person_ocd_id, t.person_ocd_id) END)
            UPDATE core.{target} t SET person_id = f.person_id FROM found f WHERE f.openstates_id = t.openstates_id AND t.person_id IS DISTINCT FROM f.person_id
            """,
            {"source": SOURCE_ID},
        )
        report[target] = dict(cur.execute(
            f"SELECT count(*) AS held, count(*) FILTER (WHERE still_published) AS published, count(*) FILTER (WHERE person_id IS NULL) AS without_person FROM core.{target}"
        ).fetchone())
    return report


def _loaded(conn: Any) -> set[str]:
    rows = conn.execute(
        "SELECT t.coverage_key FROM ingest.run_target t JOIN ingest.run r USING (run_id) WHERE r.dataset_id = %s AND t.status = 'succeeded' "
        "AND t.target = ANY(%s) GROUP BY 1 HAVING count(DISTINCT t.target) = %s", (SOURCE_ID, [f"core.{t}" for t in RECORDS], len(RECORDS)))
    return {row["coverage_key"] for row in rows}


@traced()
def load_people_records(*, again: bool = False, read: Reader = printed_rows) -> dict[str, Any]:
    """Load every kept month that is not loaded yet, then point all records at our people. ``again`` reads loaded months too."""
    kept = {key[5:]: row for key, row in current_artifacts(SOURCE_ID).items() if key.startswith("data-") and row["local_path"]}
    if not kept:
        raise FileNotFoundError("no monthly OpenStates file is kept: run `research-db bootstrap openstates-dump --data` first")
    months: dict[str, dict[str, dict[str, int]]] = {}
    with connect() as conn:
        done = set() if again else _loaded(conn)
        latest = max(_loaded(conn), default="")
        for month in sorted(kept.keys() - done):
            path = Path(kept[month]["local_path"])
            with IngestionRun(SOURCE_ID, {"step": "people records", "snapshot_key": f"data-{month}"}, mode="backfill") as run, spinner(f"OpenStates {month}: offices, names and pages of people"):
                if checksum(path) != kept[month]["checksum_sha256"]:
                    raise ValueError(f"{path.name} is not the file that was downloaded")
                with conn.transaction(), conn.cursor() as cur:
                    with span("parse", "openstates.records.read", month=month):
                        _take(cur, read(path, TABLES))
                    months[month] = {target: _store(cur, target, month, month >= latest, str(kept[month]["artifact_id"])) for target in RECORDS}
                conn.commit()
                run.record_count = sum(counts["published"] for counts in months[month].values())
                for target, counts in months[month].items():
                    run.record_target(f"core.{target}", month, parsed=counts["published"], inserted=counts["new"], existing=counts["published"] - counts["new"])
            latest = max(latest, month)
        with conn.transaction(), conn.cursor() as cur:
            held = attach(cur)
        conn.commit()
    return {"months": months, "records": held}
