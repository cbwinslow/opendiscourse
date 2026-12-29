"""Find a national economic series by its words and read its values, whoever published it.

A series has one id: ``bea:A191RC:Q`` (national accounts: code and frequency), ``bls:CUUR0000SA0:M`` (prices and
employment: code and frequency), ``frb:H15:RIFLGFCY10_N.A`` (Federal Reserve: release and code) or ``census:MARTS:SM.44X72.US.SA`` (Census indicators:
program, then measure, category, area, and SA or NSA for seasonally adjusted or not). A new publisher needs one entry in ``SOURCES``; the command, the API and the
AI tools then find its series too.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from psycopg.types.json import Jsonb

from .queries import ReadOnlyConnection, serialize_rows

MAX_VALUES = 100_000  # a daily series since 1900 has about 46,000
_SPELLED_OUT = {"gdp": "gross domestic product", "gdi": "gross domestic income", "gni": "gross national income", "pce": "personal consumption expenditures"}
_NO_WORDS = ["\x01"]  # stands in no title, so only the code can match

_STATISTICS_FILES = """
    SELECT a.remote_url, a.checksum_sha256, a.downloaded_at, f.member FROM fact.statistics_file f JOIN ingest.artifact a ON a.artifact_id = f.source_artifact_id
    WHERE f.file_no = ANY(%s) ORDER BY 1, 4
"""
_BLS_FILES = """
    WITH asked AS (SELECT unnest(%s::text[]) AS file_no)
    SELECT a.remote_url, a.checksum_sha256, a.downloaded_at, NULL::text AS member FROM asked JOIN fact.bls_file f ON asked.file_no = 'survey ' || f.survey AND f.use IN ('series', 'value')
    JOIN ingest.artifact a ON a.artifact_id = f.source_artifact_id
    UNION ALL SELECT p.source_url, p.checksum_sha256, p.fetched_at, NULL FROM asked JOIN ingest.raw_payload p ON p.payload_id = CASE WHEN asked.file_no ~ '^[0-9a-f-]{36}$' THEN asked.file_no::uuid END
    ORDER BY 3, 1, 2
"""


@dataclass(frozen=True)
class SeriesSource:
    """How one publisher's series are searched and read.

    ``search`` returns id, title, detail, unit, frequency, first_period, last_period, in_title (the words
    are in the title itself) and printed (which of equally
    long titles comes first: plain levels, then what the publisher prints most), given ``words`` (LIKE patterns that must all match), ``code`` and ``cap``. ``values`` returns period, amount,
    status and file_no, newest first, given ``first``, ``second`` (the parts of the id), ``start``, ``end`` and ``limit``.
    ``plain`` is the words without pattern signs. Both may use ``listed``, our own titles and units for nine BLS series. ``files`` names the evidence behind the given file_no values.
    """

    publisher: str
    search: str
    values: str
    files: str = _STATISTICS_FILES


SOURCES: dict[str, SeriesSource] = {
    "bea": SeriesSource(
        "Bureau of Economic Analysis, national accounts",
        """
        WITH found AS (
            SELECT s.series_code, s.label, s.label ILIKE ALL (%(words)s) AS in_title, s.metric, s.calculation, count(l.line_no) AS printed, min(t.title) AS table_title
            FROM fact.national_account_series s
            LEFT JOIN fact.national_account_line l USING (series_code)
            LEFT JOIN fact.national_account_table t USING (table_id)
            GROUP BY s.series_code
            HAVING lower(s.series_code) = lower(%(code)s)
                OR concat_ws(' ', s.label, s.metric, string_agg(t.title, ' ')) ILIKE ALL (%(words)s)
            ORDER BY lower(s.series_code) = lower(%(code)s) DESC, s.label ILIKE ALL (%(words)s) DESC, length(s.label), s.calculation = 'Level' DESC, count(l.line_no) DESC, s.series_code
            LIMIT %(cap)s
        )
        SELECT 'bea:' || f.series_code || ':' || q.frequency AS id, f.label AS title, f.table_title AS detail, concat_ws(', ', f.metric, nullif(f.calculation, 'Level')) AS unit,
               CASE q.frequency WHEN 'A' THEN 'Annual' WHEN 'Q' THEN 'Quarterly' ELSE 'Monthly' END AS frequency,
               p.first_period, p.last_period, f.in_title, f.printed + CASE f.calculation WHEN 'Level' THEN 100000 ELSE 0 END AS printed
        FROM found f CROSS JOIN (VALUES ('A'), ('Q'), ('M')) q(frequency)
        CROSS JOIN LATERAL (SELECT min(v.period_start) AS first_period, max(v.period_start) AS last_period FROM fact.national_account_value v
                            WHERE v.series_code = f.series_code AND v.frequency = q.frequency) p
        WHERE p.first_period IS NOT NULL
        """,
        """
        SELECT v.period_start AS period, v.amount, NULL::text AS status, r.file_no
        FROM fact.national_account v JOIN fact.national_account_value r USING (series_code, frequency, period_start)
        WHERE v.series_code = %(first)s AND v.frequency = %(second)s
          AND v.period_start BETWEEN %(start)s AND %(end)s ORDER BY 1 DESC LIMIT %(limit)s
        """,
    ),
    "bls": SeriesSource(
        "Bureau of Labor Statistics",
        """
        WITH listed AS (
            SELECT l.*, EXISTS (SELECT 1 FROM fact.bls_survey b WHERE b.survey = lower(left(l.series_id, 2))) AS whole
            FROM jsonb_to_recordset(%(listed)s) AS l(series_id text, dataset text, title text, survey text, unit text, label text, category text, adjusted boolean)
            WHERE lower(l.series_id) = lower(%(code)s) OR concat_ws(' ', l.title, l.survey, l.label, l.category) ILIKE ALL (%(words)s)
        ), found AS (
            SELECT series_id FROM fact.bls_search(%(plain)s, %(cap)s) UNION SELECT series_id FROM listed WHERE whole UNION SELECT unnest(ARRAY[%(code)s, upper(%(code)s)])
        ), described AS (
            SELECT d.*, l.title AS our_title, l.unit, l.adjusted, b.title AS survey_title, b.last_year,
                   CASE WHEN d.begin_period ~ '^M(0[1-9]|1[0-2])' THEN 'M' WHEN d.begin_period ~ '^Q0[1-4]' THEN 'Q' WHEN d.begin_period ~ '^S0[12]' THEN 'S' ELSE 'A' END AS frequency
            FROM found f CROSS JOIN LATERAL fact.bls_describe(f.series_id) d JOIN fact.bls_survey b USING (survey) LEFT JOIN listed l ON l.series_id = d.series_id
        )
        SELECT 'bls:' || d.series_id || ':' || d.frequency AS id, coalesce(d.our_title, d.title) AS title, coalesce(d.survey_title, 'BLS survey ' || d.survey) AS detail, d.unit,
               CASE d.frequency WHEN 'M' THEN 'Monthly' WHEN 'Q' THEN 'Quarterly' WHEN 'S' THEN 'Half-yearly' ELSE 'Annual' END AS frequency,
               make_date(d.begin_year, CASE WHEN d.begin_period ~ '^M(0[1-9]|1[0-2])' THEN right(d.begin_period, 2)::int WHEN d.begin_period ~ '^Q0[1-4]' THEN right(d.begin_period, 2)::int * 3 - 2 WHEN d.begin_period ~ '^S0[12]' THEN right(d.begin_period, 2)::int * 6 - 5 ELSE 1 END, 1) AS first_period, make_date(coalesce(d.end_year, d.last_year), CASE WHEN d.end_period ~ '^M(0[1-9]|1[0-2])' THEN right(d.end_period, 2)::int WHEN d.end_period ~ '^Q0[1-4]' THEN right(d.end_period, 2)::int * 3 - 2 WHEN d.end_period ~ '^S0[12]' THEN right(d.end_period, 2)::int * 6 - 5 ELSE 1 END, 1) AS last_period,
               coalesce(d.our_title, d.title) ILIKE ALL (%(words)s) AS in_title, CASE WHEN d.adjusted IS NULL THEN 0 ELSE 1 + d.adjusted::int END + coalesce(d.end_year, d.last_year) * 10 AS printed
        FROM described d WHERE d.begin_year IS NOT NULL
        UNION ALL
        SELECT 'bls:' || s.series_id || ':M', s.title, s.survey, s.unit, 'Monthly', p.first_period, p.last_period, s.title ILIKE ALL (%(words)s), s.adjusted::int
        FROM listed s
        CROSS JOIN LATERAL (SELECT min(m.period_start) AS first_period, max(m.period_start) AS last_period FROM fact.measurement m
                            WHERE m.dataset_id = s.dataset AND m.field_id = s.series_id) p
        WHERE NOT s.whole AND p.first_period IS NOT NULL
        """,
        """
        WITH listed AS (SELECT * FROM jsonb_to_recordset(%(listed)s) AS s(series_id text, dataset text, multiplier integer) WHERE s.series_id = %(first)s)
        SELECT * FROM (
            SELECT DISTINCT ON (period) make_date(h.year, CASE WHEN h.period ~ '^M(0[1-9]|1[0-2])' THEN right(h.period, 2)::int WHEN h.period ~ '^Q0[1-4]' THEN right(h.period, 2)::int * 3 - 2 WHEN h.period ~ '^S0[12]' THEN right(h.period, 2)::int * 6 - 5 ELSE 1 END, 1) AS period, h.value * coalesce((SELECT multiplier FROM listed), 1) AS amount,
                   CASE WHEN h.value IS NULL THEN 'not published' ELSE coalesce(c.title, h.notes) END AS status, 'survey ' || lower(left(%(first)s, 2)) AS file_no
            FROM fact.bls_history(%(first)s) h LEFT JOIN fact.bls_code c ON c.survey = lower(left(%(first)s, 2)) AND c.name = 'footnote' AND c.code = h.notes
            WHERE CASE WHEN h.period ~ '^M(0[1-9]|1[0-2])' THEN 'M' WHEN h.period ~ '^Q0[1-4]' THEN 'Q' WHEN h.period ~ '^S0[12]' THEN 'S' ELSE 'A' END = %(second)s
            ORDER BY period, h.period
        ) whole WHERE period BETWEEN %(start)s AND %(end)s
        UNION ALL
        SELECT m.period_start, m.value_numeric * s.multiplier, CASE WHEN m.value_numeric IS NULL THEN 'not published' END, m.source_payload_id::text
        FROM listed s JOIN fact.measurement m ON m.dataset_id = s.dataset AND m.field_id = s.series_id
        WHERE %(second)s = 'M' AND m.period_start BETWEEN %(start)s AND %(end)s AND NOT EXISTS (SELECT 1 FROM fact.bls_survey b WHERE b.survey = lower(left(%(first)s, 2)))
        ORDER BY 1 DESC LIMIT %(limit)s
        """,
        _BLS_FILES,
    ),
    "frb": SeriesSource(
        "Board of Governors of the Federal Reserve System",
        """
        WITH found AS (
            SELECT s.*, s.title ILIKE ALL (%(words)s) AS in_title FROM fact.federal_reserve_series s
            WHERE lower(s.series_code) = lower(%(code)s) OR concat_ws(' ', s.release, s.title, s.description, s.frequency) ILIKE ALL (%(words)s)
            ORDER BY lower(s.series_code) = lower(%(code)s) DESC, s.title ILIKE ALL (%(words)s) DESC, length(s.title), s.release, s.series_code
            LIMIT %(cap)s
        )
        SELECT 'frb:' || f.release || ':' || f.series_code AS id, f.title, 'Release ' || f.release AS detail,
               CASE WHEN f.unit = 'Currency' THEN coalesce(f.currency, 'Currency') ELSE f.unit END AS unit, f.frequency, p.first_period, p.last_period, f.in_title, 1 AS printed
        FROM found f
        CROSS JOIN LATERAL (SELECT min(v.period_end) AS first_period, max(v.period_end) AS last_period FROM fact.federal_reserve_value v
                            WHERE v.release = f.release AND v.series_code = f.series_code) p
        """,
        """
        SELECT v.period_end AS period, v.amount, v.status, r.file_no
        FROM fact.federal_reserve v JOIN fact.federal_reserve_value r USING (release, series_code, period_end)
        WHERE v.release = %(first)s AND v.series_code = %(second)s
          AND v.period_end BETWEEN %(start)s AND %(end)s ORDER BY 1 DESC LIMIT %(limit)s
        """,
    ),
    "census": SeriesSource(
        "Census Bureau, economic indicators",
        """
        WITH described AS (
            SELECT p.program, p.title AS program_title, p.frequency, m.unit, m.code AS measure_code, c.code AS category_code, a.code AS area_code, j.adjusted,
                   concat_ws('.', m.code, c.code, a.code, CASE WHEN j.adjusted THEN 'SA' ELSE 'NSA' END) AS code, m.title || ': ' || c.title AS title,
                   a.title || CASE WHEN j.adjusted THEN ', seasonally adjusted' ELSE ', not seasonally adjusted' END AS place,
                   (a.code = 'US')::int * 10000 + j.adjusted::int * 5000 - c.position AS printed
            FROM fact.economic_indicator_program p
            JOIN fact.economic_indicator_code m ON m.program = p.program AND m.kind = 'measure'
            JOIN fact.economic_indicator_code c ON c.program = p.program AND c.kind = 'category'
            JOIN fact.economic_indicator_code a ON a.program = p.program AND a.kind = 'area'
            CROSS JOIN (VALUES (true), (false)) j(adjusted)
        ), found AS (
            SELECT d.*, d.title ILIKE ALL (%(words)s) AS in_title FROM described d
            -- Most combinations of the codes were never published: one step into the index tells, instead of a pass over all values.
            CROSS JOIN LATERAL (SELECT FROM fact.economic_indicator_value v WHERE v.program = d.program AND v.category_code = d.category_code
                                AND v.measure_code = d.measure_code AND v.area_code = d.area_code AND v.seasonally_adjusted = d.adjusted LIMIT 1) held
            WHERE lower(d.code) = lower(%(code)s) OR concat_ws(' ', d.program, d.code, d.program_title, d.title, d.place) ILIKE ALL (%(words)s)
            ORDER BY lower(d.code) = lower(%(code)s) DESC, d.title ILIKE ALL (%(words)s) DESC, length(d.title), d.printed DESC, d.program, d.code
            LIMIT %(cap)s
        )
        SELECT 'census:' || f.program || ':' || f.code AS id, f.title, f.program_title || '; ' || f.place AS detail,
               CASE f.unit WHEN 'MLN$' THEN 'Dollars' WHEN 'DOL' THEN 'Dollars' WHEN 'K' THEN 'Number' WHEN 'UNITS' THEN 'Number' WHEN 'PCT' THEN 'Percent'
                           WHEN 'RATIO' THEN 'Ratio' WHEN 'MO' THEN 'Months' ELSE f.unit END AS unit,
               CASE f.frequency WHEN 'month' THEN 'Monthly' ELSE 'Quarterly' END AS frequency, p.first_period, p.last_period, f.in_title, f.printed
        FROM found f
        CROSS JOIN LATERAL (SELECT min(v.period_start) AS first_period, max(v.period_start) AS last_period FROM fact.economic_indicator_value v
                            WHERE v.program = f.program AND v.category_code = f.category_code AND v.measure_code = f.measure_code AND v.area_code = f.area_code
                              AND v.seasonally_adjusted = f.adjusted AND NOT (v.program = 'MHS' AND v.period_start >= '2014-01-01')) p
        """,
        """
        SELECT v.period_start AS period, v.value * CASE m.unit WHEN 'MLN$' THEN 1000000 WHEN 'K' THEN 1000 ELSE 1 END AS amount, v.status, v.file_no
        FROM fact.economic_indicator_value v
        JOIN fact.economic_indicator_code m ON m.program = v.program AND m.kind = 'measure' AND m.code = v.measure_code
        WHERE v.program = %(first)s AND v.measure_code = split_part(%(second)s, '.', 1) AND v.category_code = split_part(%(second)s, '.', 2)
          AND v.area_code = split_part(%(second)s, '.', 3) AND v.seasonally_adjusted = (split_part(%(second)s, '.', 4) = 'SA')
          AND NOT (v.program = 'MHS' AND v.period_start >= '2014-01-01')
          AND v.period_start BETWEEN %(start)s AND %(end)s ORDER BY 1 DESC LIMIT %(limit)s
        """,
    ),
}


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if key not in ("in_title", "printed")}


@cache
def _listed() -> Jsonb:
    """The BLS series we load, with their titles and units: BLS sends its figures without either."""
    path = Path(__file__).resolve().parents[3] / "inventory" / "core_bls_series.yaml"
    return Jsonb(yaml.safe_load(path.read_text())["series"])


def is_series_id(text: str) -> bool:
    """Whether ``text`` looks like an id of this module, not like words to search for."""
    parts = text.strip().split(":")
    return len(parts) == 3 and parts[0].lower() in SOURCES and all(parts)


def find_series(conn: ReadOnlyConnection, q: str, *, source: str | None = None, limit: int = 25) -> dict[str, Any]:
    """Series whose title or printed table has every word of ``q``, or whose code is ``q``; the shortest titles come first."""
    cleaned = " ".join((q or "").split())
    if not cleaned:
        raise ValueError("Search query 'q' must not be empty.")
    if source is not None and source not in SOURCES:
        raise ValueError(f"source must be one of {sorted(SOURCES)}")
    cap = max(1, min(limit, 100))
    escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    words = [part for word in escaped.split(" ") for part in _SPELLED_OUT.get(word.lower(), word).split(" ")]
    given = {"code": cleaned, "words": [f"%{word}%" for word in words], "plain": [word.replace("\\", "") for word in words], "cap": cap, "listed": _listed()}
    rows: list[dict[str, Any]] = []
    for name in [source] if source else SOURCES:
        rows += [{**row, "publisher": SOURCES[name].publisher} for row in conn.execute(SOURCES[name].search, given).fetchall()]
    rows.sort(key=lambda row: (cleaned.lower() not in row["id"].lower().split(":")[1:], not row["in_title"], len(row["title"]), -row["printed"], row["id"]))
    return {"query": cleaned, "series": serialize_rows([_public(row) for row in rows[:cap]])}


def get_series(conn: ReadOnlyConnection, series_id: str, *, start: date | None = None, end: date | None = None, limit: int = 1_000) -> dict[str, Any] | None:
    """The values of one series, newest first, in full units, with the files they come from; None when there is no such series."""
    if not is_series_id(series_id):
        raise ValueError(f"A series id looks like bea:A191RC:Q, bls:CUUR0000SA0:M, frb:H15:RIFLGFCY10_N.A or census:MARTS:SM.44X72.US.SA, not {series_id!r}")
    wanted = series_id.strip().lower()
    name, first, second = wanted.split(":")
    source = SOURCES[name]
    # Its own search describes it; one code can stand for several frequencies or releases.
    described = conn.execute(source.search, {"code": second if name in ("frb", "census") else first, "words": _NO_WORDS, "plain": [], "cap": 100, "listed": _listed()}).fetchall()
    about = next((row for row in described if row["id"].lower() == wanted), None)
    if about is None:
        return None
    code = about["id"].split(":")  # as the publisher spells it
    cap = max(1, min(limit, MAX_VALUES))
    rows = conn.execute(source.values, {"first": code[1], "second": code[2], "start": start or date(1, 1, 1), "end": end or date(9999, 12, 31), "limit": cap + 1, "listed": _listed()}).fetchall()
    files = conn.execute(source.files, (sorted({row["file_no"] for row in rows[:cap]}),)).fetchall()
    return {
        "series": serialize_rows([{**_public(about), "publisher": source.publisher}])[0],
        "values": serialize_rows([{key: row[key] for key in ("period", "amount", "status")} for row in rows[:cap]]),
        "more": len(rows) > cap,
        "files": serialize_rows([dict(row) for row in files]),
    }
