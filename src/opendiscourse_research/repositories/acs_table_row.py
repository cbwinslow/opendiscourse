"""SQL for packed ACS table rows (``fact.acs_table_row``)."""

from __future__ import annotations

from typing import Any

import psycopg


def district_boundaries(conn: psycopg.Connection, vintage: int) -> dict[str, tuple[Any, Any]]:
    """Map congressional-district GEOID to ``(geography_id, boundary_id)`` for one boundary vintage."""
    rows = conn.execute(
        """
        SELECT g.geoid, g.geography_id, b.boundary_id
        FROM core.geography g
        JOIN core.geography_boundary b ON b.geography_id = g.geography_id
        WHERE g.geography_type = 'congressional_district' AND b.boundary_vintage = %s
        """,
        (vintage,),
    ).fetchall()
    return {r["geoid"] if isinstance(r, dict) else r[0]: (
        r["geography_id"] if isinstance(r, dict) else r[1],
        r["boundary_id"] if isinstance(r, dict) else r[2],
    ) for r in rows}


def catalog_estimate_fields(conn: psycopg.Connection, release_year: int) -> dict[str, list[str]]:
    """Estimate field ids per table in packing order (sorted by field id), for one release."""
    rows = conn.execute(
        """
        SELECT metadata->>'table_id' AS table_id, field_id
        FROM catalog.dataset_field
        WHERE dataset_id = 'census.acs_5_bulk' AND valid_from = make_date(%s, 1, 1)
          AND field_id ~ '^[A-Z0-9]+_E[0-9]+$'
        ORDER BY 1, field_id
        """,
        (release_year,),
    ).fetchall()
    out: dict[str, list[str]] = {}
    for row in rows:
        table_id, field_id = (row["table_id"], row["field_id"]) if isinstance(row, dict) else (row[0], row[1])
        out.setdefault(table_id, []).append(field_id)
    return out


INSERT_SQL = """
INSERT INTO fact.acs_table_row (
    release_year, period_start, period_end, survey_window_years, geography_id, boundary_id,
    table_id, field_count, field_order_sha256, estimates, margins_of_error,
    source_artifact_id, source_ordinal
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (release_year, geography_id, table_id) DO NOTHING
"""


def insert_rows(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert packed rows; existing keys are left untouched. Returns rows actually inserted."""
    inserted = 0
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(INSERT_SQL, row)
            inserted += cur.rowcount
    return inserted


def count_rows(conn: psycopg.Connection, release_year: int) -> int:
    """Stored packed rows for one release."""
    row = conn.execute("SELECT count(*) AS n FROM fact.acs_table_row WHERE release_year = %s", (release_year,)).fetchone()
    return int(row["n"] if isinstance(row, dict) else row[0])


def catalog_labels(conn: psycopg.Connection, release_year: int) -> dict[str, str]:
    """Field id to catalog label for one ACS release."""
    rows = conn.execute(
        "SELECT field_id, label FROM catalog.dataset_field "
        "WHERE dataset_id = 'census.acs_5_bulk' AND valid_from = make_date(%s, 1, 1)",
        (release_year,),
    ).fetchall()
    return {r["field_id"]: r["label"] or "" for r in rows}


def district_facts(conn: psycopg.Connection, release_year: int, geoid: str) -> dict[str, tuple[float | None, float | None]]:
    """Every packed estimate and margin for one district, keyed by estimate field id."""
    rows = conn.execute(
        """
        SELECT v.estimate_field_id, v.estimate, v.margin_of_error
        FROM fact.acs_table_row_field v JOIN core.geography g USING (geography_id)
        WHERE v.release_year = %s AND g.geography_type = 'congressional_district' AND g.geoid = %s
        """,
        (release_year, geoid),
    ).fetchall()
    return {r["estimate_field_id"]: (r["estimate"], r["margin_of_error"]) for r in rows}


def add_catalog_fields(conn: psycopg.Connection, release_year: int, tables: dict[str, dict[str, str]], artifact_id: str) -> None:
    """Record estimate field labels for a release; the field-level view reads array positions from these.

    They are kept under the bulk dataset, whose field ids name the same published tables.
    """
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO catalog.dataset_field (dataset_id, field_id, label, data_type, valid_from, metadata, source_artifact_id) "
            "VALUES ('census.acs_5_bulk', %s, %s, 'numeric', make_date(%s, 1, 1), jsonb_build_object('table_id', %s::text), %s) "
            "ON CONFLICT (dataset_id, field_id, valid_from) DO NOTHING",
            [(field, label, release_year, table, artifact_id) for table, fields in tables.items() for field, label in fields.items()],
        )


class PlaceResolver:
    """Finds geography and map ids by official code, adding a place the warehouse has not seen."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn
        self._places: dict[str, dict[str, Any]] = {}
        self._maps: dict[tuple[str, int], dict[Any, Any]] = {}

    def _known(self, geography_type: str) -> dict[str, Any]:
        if geography_type not in self._places:
            rows = self._conn.execute(
                "SELECT geoid, geography_id FROM core.geography WHERE geography_type = %s", (geography_type,)
            ).fetchall()
            self._places[geography_type] = {r["geoid"]: r["geography_id"] for r in rows}
        return self._places[geography_type]

    def _boundaries(self, geography_type: str, vintage: int) -> dict[Any, Any]:
        key = (geography_type, vintage)
        if key not in self._maps:
            rows = self._conn.execute(
                "SELECT b.geography_id, b.boundary_id FROM core.geography_boundary b JOIN core.geography g USING (geography_id) "
                "WHERE g.geography_type = %s AND b.boundary_vintage = %s",
                key,
            ).fetchall()
            self._maps[key] = {r["geography_id"]: r["boundary_id"] for r in rows}
        return self._maps[key]

    def resolve(self, geography_type: str, geoid: str, name: str, vintage: int) -> tuple[Any, Any]:
        """``(geography_id, boundary_id)``; the boundary is None when that map is not loaded."""
        known = self._known(geography_type)
        if geoid not in known:
            state = None if geography_type == "nation" else geoid[:2]
            county = geoid[2:] if geography_type == "county" else None
            # A district's name changes with every Congress, so it is not stored on the place.
            label = None if geography_type == "congressional_district" else name
            row = self._conn.execute(
                "INSERT INTO core.geography (geography_type, geoid, name, state_fips, county_fips) VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (geography_type, geoid) DO UPDATE SET geoid = EXCLUDED.geoid RETURNING geography_id",
                (geography_type, geoid, label, state, county),
            ).fetchone()
            assert row is not None
            known[geoid] = row["geography_id"]
        return known[geoid], self._boundaries(geography_type, vintage).get(known[geoid])


def copy_rows(conn: psycopg.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Insert many packed rows at once; existing keys are left untouched. Returns rows inserted."""
    columns = (
        "release_year, period_start, period_end, survey_window_years, geography_id, boundary_id, table_id, "
        "field_count, field_order_sha256, estimates, margins_of_error, source_artifact_id, source_ordinal"
    )
    with conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE IF NOT EXISTS acs_row_in (LIKE fact.acs_table_row INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("TRUNCATE acs_row_in")
        with cur.copy(f"COPY acs_row_in ({columns}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute(
            f"INSERT INTO fact.acs_table_row ({columns}) SELECT {columns} FROM acs_row_in "
            "ON CONFLICT (release_year, geography_id, table_id) DO NOTHING"
        )
        return cur.rowcount
