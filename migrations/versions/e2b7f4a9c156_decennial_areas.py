"""The complete decennial census: ``fact.decennial_area``, ``decennial_table``, ``decennial_field``, ``decennial_value``.

``fact.decennial_dhc_value`` (two figures for states and counties) stays until the new tables are loaded and proved.

Revision ID: e2b7f4a9c156
Revises: d4e8b1a6c793
"""

from __future__ import annotations

from alembic import op

revision = "e2b7f4a9c156"
down_revision = "d4e8b1a6c793"
branch_labels = None
depends_on = None

AREA_COLUMNS = """
    fileid stusab sumlev geovar geocomp chariter cifsn logrecno geoid geocode region division state statens county countycc countyns
    cousub cousubcc cousubns submcd submcdcc submcdns estatefp estatecc estatens concit concitcc concitns place placecc placens tract blkgrp
    block aianhh aihhtli aianhhfp aianhhcc aianhhns aits aitsfp aitscc aitsns ttract btbg anrc anrccc anrcns cbsa memi csa metdiv necta nmemi
    cnecta nectadiv cbsapci nectapci ua uatype ur cd116 cd118 cd119 cd120 cd121 sldu18 sldu22 sldu24 sldu26 sldu28 sldl18 sldl22 sldl24
    sldl26 sldl28 vtd vtdi zcta sdelm sdsec sduni puma arealand areawatr basename name funcstat gcuni pop100 hu100 intptlat intptlon lsadc
    partflag uga
""".split()
AREA_NUMBERS = {"logrecno": "integer", "arealand": "bigint", "areawatr": "bigint", "pop100": "integer", "hu100": "integer",
                "intptlat": "numeric", "intptlon": "numeric"}


def upgrade() -> None:
    """Create the four tables and two ways to read them that look the keys up first."""
    columns = ", ".join(f"{n} {AREA_NUMBERS.get(n, 'text')}" + (" NOT NULL" if n in ("geoid", "sumlev", "geocomp") else "") for n in AREA_COLUMNS)
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS fact.decennial_area (
            census_year smallint NOT NULL,
            area_no integer NOT NULL,
            {columns},
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            CONSTRAINT decennial_area_pkey PRIMARY KEY (census_year, area_no),
            CONSTRAINT decennial_area_geoid_key UNIQUE (geoid, census_year)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS decennial_area_level_idx ON fact.decennial_area (census_year, sumlev, geocomp, state)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.decennial_table (
            table_key integer NOT NULL,
            census_year smallint NOT NULL,
            product text NOT NULL,
            table_id text NOT NULL,
            title text NOT NULL,
            universe text,
            file_part smallint NOT NULL,
            field_count smallint NOT NULL,
            area_count integer NOT NULL,
            source_digest text NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            loaded_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT decennial_table_pkey PRIMARY KEY (table_key),
            CONSTRAINT decennial_table_table_id_key UNIQUE (census_year, product, table_id)
        )
        """
    )
    op.execute("COMMENT ON COLUMN fact.decennial_table.source_digest IS 'Checksum of the checksums of every file the table was read from'")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.decennial_field (
            table_key integer NOT NULL REFERENCES fact.decennial_table(table_key) ON DELETE CASCADE,
            position smallint NOT NULL,
            field_id text NOT NULL,
            label text NOT NULL,
            CONSTRAINT decennial_field_pkey PRIMARY KEY (table_key, position),
            CONSTRAINT decennial_field_field_id_key UNIQUE (field_id, table_key)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.decennial_value (
            table_key integer NOT NULL,
            area_no integer NOT NULL,
            figures double precision[] NOT NULL,
            CONSTRAINT decennial_value_pkey PRIMARY KEY (table_key, area_no)
        )
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fact.decennial_numbers(p_field text, p_year integer, p_level text, p_state text DEFAULT NULL)
        RETURNS TABLE (geoid text, name text, figure double precision)
        LANGUAGE plpgsql STABLE AS $$
        DECLARE k integer; n smallint; low integer; high integer;
        BEGIN
            SELECT f.table_key, f.position INTO k, n FROM fact.decennial_field f JOIN fact.decennial_table t USING (table_key)
            WHERE t.census_year = p_year AND f.field_id = p_field;
            IF n IS NULL THEN
                RAISE EXCEPTION 'no field % in the loaded % census', p_field, p_year;
            END IF;
            -- Areas of one level or state stand close together, so the range lets a compressed table skip the rest.
            SELECT min(a.area_no), max(a.area_no) INTO low, high FROM fact.decennial_area a
            WHERE a.census_year = p_year AND a.sumlev = p_level AND a.geocomp = '00' AND (p_state IS NULL OR a.state = p_state);
            RETURN QUERY EXECUTE
                'SELECT a.geoid, a.name, v.figures[$1] FROM fact.decennial_area a JOIN fact.decennial_value v USING (area_no) '
                'WHERE a.census_year = $2 AND a.sumlev = $3 AND a.geocomp = ''00'' AND ($4 IS NULL OR a.state = $4) '
                'AND v.table_key = $5 AND v.area_no BETWEEN $6 AND $7'
                USING n, p_year, p_level, p_state, k, low, high;
        END $$
        """
    )
    op.execute(
        "COMMENT ON FUNCTION fact.decennial_numbers(text, integer, text, text) IS 'One published figure, such as P0010001, for every whole area of one level (040 state, "
        "050 county, 140 tract, 150 block group, 100 block), for the country or one state by its two-digit code'"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fact.decennial_profile(p_geoid text, p_year integer)
        RETURNS TABLE (table_id text, title text, figures double precision[], table_key integer)
        LANGUAGE plpgsql STABLE AS $$
        DECLARE place integer; low integer := p_year * 1000000;
        BEGIN
            SELECT a.area_no INTO place FROM fact.decennial_area a WHERE a.geoid = p_geoid AND a.census_year = p_year;
            IF place IS NULL THEN
                RAISE EXCEPTION 'no area % in the loaded % census', p_geoid, p_year;
            END IF;
            RETURN QUERY EXECUTE
                'SELECT t.table_id, t.title, v.figures, t.table_key FROM fact.decennial_value v JOIN fact.decennial_table t USING (table_key) '
                'WHERE v.area_no = $1 AND v.table_key >= $2 AND v.table_key < $2 + 1000000'
                USING place, low;
        END $$
        """
    )
    op.execute("COMMENT ON FUNCTION fact.decennial_profile IS 'Every published census table of one area, by its GEOID such as 0500000US51059'")


def downgrade() -> None:
    """Drop everything; the census can be loaded again from the retained files."""
    op.execute("DROP FUNCTION IF EXISTS fact.decennial_profile(text, integer)")
    op.execute("DROP FUNCTION IF EXISTS fact.decennial_numbers(text, integer, text, text)")
    for table in ("decennial_value", "decennial_field", "decennial_table", "decennial_area"):
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
