"""Every ACS table for every published area: ``fact.acs_area``, ``acs_area_table``, ``acs_area_field``, ``acs_area_value``.

Creates empty ordinary tables only. The loader turns the value table into a compressed one where TimescaleDB is
installed, so applying this revision never depends on the extension.

Revision ID: a4e9c7b2d156
Revises: d2b7f4c81e93
"""

from __future__ import annotations

from alembic import op

revision = "a4e9c7b2d156"
down_revision = "d2b7f4c81e93"
branch_labels = None
depends_on = None

AREA_COLUMNS = (
    "fileid stusab sumlevel component us region division state county cousub place tract blkgrp concit aianhh aianhhfp aihhtli aits aitsfp "
    "anrc cbsa csa metdiv macc memi necta cnecta nectadiv ua cdcurr sldu sldl zcta5 submcd sdelm sdsec sduni ur pci puma5 geo_id name bttr "
    "btbg tl_geo_id"
).split()


def upgrade() -> None:
    """Create the four tables, a view with readable keys and a lookup of one named number."""
    columns = ", ".join(f"{name} text" + (" NOT NULL" if name == "geo_id" else "") for name in AREA_COLUMNS)
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS fact.acs_area (
            release_year smallint NOT NULL,
            window_years smallint NOT NULL,
            area_no integer NOT NULL,
            {columns},
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            CONSTRAINT acs_area_pkey PRIMARY KEY (release_year, window_years, area_no),
            CONSTRAINT acs_area_geo_id_key UNIQUE (geo_id, release_year, window_years)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS acs_area_level_idx ON fact.acs_area (release_year, window_years, sumlevel, component)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_area_table (
            table_key integer NOT NULL,
            release_year smallint NOT NULL,
            window_years smallint NOT NULL,
            table_id text NOT NULL,
            title text NOT NULL,
            universe text,
            source_member text NOT NULL,
            field_count smallint NOT NULL,
            has_margins boolean NOT NULL,
            area_count integer NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            loaded_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT acs_area_table_pkey PRIMARY KEY (table_key),
            CONSTRAINT acs_area_table_table_id_key UNIQUE (release_year, window_years, table_id),
            CONSTRAINT acs_area_table_window_check CHECK (window_years IN (1, 5))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_area_field (
            table_key integer NOT NULL REFERENCES fact.acs_area_table(table_key) ON DELETE CASCADE,
            line numeric NOT NULL,
            position smallint,
            field_id text,
            indent smallint NOT NULL,
            label text NOT NULL,
            value_type text NOT NULL,
            CONSTRAINT acs_area_field_pkey PRIMARY KEY (table_key, line),
            CONSTRAINT acs_area_field_position_key UNIQUE (table_key, position)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_area_value (
            table_key integer NOT NULL,
            area_no integer NOT NULL,
            estimates double precision[] NOT NULL,
            margins double precision[],
            CONSTRAINT acs_area_value_pkey PRIMARY KEY (table_key, area_no)
        )
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW fact.acs_area_row AS
        SELECT t.release_year, t.window_years, t.table_id, a.geo_id, a.name, a.sumlevel, a.component, v.estimates, v.margins, t.table_key, v.area_no
        FROM fact.acs_area_table t
        JOIN fact.acs_area_value v USING (table_key)
        JOIN fact.acs_area a ON a.release_year = t.release_year AND a.window_years = t.window_years AND a.area_no = v.area_no
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fact.acs_area_numbers(p_field text, p_year integer, p_level text, p_window integer DEFAULT 5)
        RETURNS TABLE (geo_id text, name text, estimate double precision, margin double precision)
        LANGUAGE plpgsql STABLE AS $$
        DECLARE k integer; n smallint;
        BEGIN
            SELECT t.table_key, f.position INTO k, n FROM fact.acs_area_table t JOIN fact.acs_area_field f USING (table_key)
            WHERE t.release_year = p_year AND t.window_years = p_window AND t.table_id = split_part(p_field, '_', 1) AND f.field_id = p_field;
            IF n IS NULL THEN
                RAISE EXCEPTION 'no field % in the loaded %-year release %', p_field, p_window, p_year;
            END IF;
            RETURN QUERY EXECUTE
                'SELECT a.geo_id, a.name, v.estimates[$1], v.margins[$1] FROM fact.acs_area a JOIN fact.acs_area_value v USING (area_no) '
                'WHERE a.release_year = $2 AND a.window_years = $3 AND a.sumlevel = $4 AND a.component = ''00'' AND v.table_key = ' || k
                USING n, p_year, p_window, p_level;
        END $$
        """
    )
    op.execute(
        "COMMENT ON FUNCTION fact.acs_area_numbers IS 'One published number, such as B19013_001, for every whole area of one level (040 state, "
        "050 county, 140 tract, 150 block group, 500 congressional district), with its margin of error'"
    )


def downgrade() -> None:
    """Drop everything; each release can be loaded again from the retained files."""
    op.execute("DROP FUNCTION IF EXISTS fact.acs_area_numbers(text, integer, text, integer)")
    op.execute("DROP VIEW IF EXISTS fact.acs_area_row")
    for table in ("acs_area_value", "acs_area_field", "acs_area_table", "acs_area"):
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
