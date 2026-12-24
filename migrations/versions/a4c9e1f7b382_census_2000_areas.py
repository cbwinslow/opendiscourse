"""Room for the 2000 census in ``fact.decennial_area``: nineteen columns only its area list has.

Blocks are level 101 in the area list of 2000 and 100 in the other two and in Census's API, so
``fact.decennial_numbers`` accepts 100 for all three.

Revision ID: a4c9e1f7b382
Revises: f8d2a6b3e071
"""

from __future__ import annotations

from alembic import op

revision = "a4c9e1f7b382"
down_revision = "f8d2a6b3e071"
branch_labels = None
depends_on = None

COLUMNS = ("statece", "placedc", "msacmsa", "masc", "cmsa", "macci", "pmsa", "necma", "necmacci", "necmasc", "exi", "cd106", "sldu00", "sldl00", "zcta3", "taz", "puma1",
           "macc", "uacp")


def _function(level: str) -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION fact.decennial_numbers(p_field text, p_year integer, p_level text, p_state text DEFAULT NULL)
        RETURNS TABLE (geoid text, name text, figure double precision)
        LANGUAGE plpgsql STABLE AS $$
        DECLARE k integer; n smallint; low integer; high integer; printed text := {level};
        BEGIN
            SELECT f.table_key, f.position INTO k, n FROM fact.decennial_field f JOIN fact.decennial_table t USING (table_key)
            WHERE t.census_year = p_year AND f.field_id = p_field;
            IF n IS NULL THEN
                RAISE EXCEPTION 'no field % in the loaded % census', p_field, p_year;
            END IF;
            -- Areas of one level or state stand close together, so the range lets a compressed table skip the rest.
            SELECT min(a.area_no), max(a.area_no) INTO low, high FROM fact.decennial_area a
            WHERE a.census_year = p_year AND a.sumlev = printed AND a.geocomp = '00' AND (p_state IS NULL OR a.state = p_state);
            RETURN QUERY EXECUTE
                'SELECT a.geoid, a.name, v.figures[$1] FROM fact.decennial_area a JOIN fact.decennial_value v USING (area_no) '
                'WHERE a.census_year = $2 AND a.sumlev = $3 AND a.geocomp = ''00'' AND ($4 IS NULL OR a.state = $4) '
                'AND v.table_key = $5 AND v.area_no BETWEEN $6 AND $7'
                USING n, p_year, printed, p_state, k, low, high;
        END $$
        """
    )


def upgrade() -> None:
    """Add the columns and let the function find the blocks of 2000."""
    for name in COLUMNS:
        op.execute(f"ALTER TABLE fact.decennial_area ADD COLUMN IF NOT EXISTS {name} text")
    _function("CASE WHEN p_year = 2000 AND p_level = '100' THEN '101' ELSE p_level END")


def downgrade() -> None:
    """Drop the columns; the 2000 census can be loaded again from the retained files."""
    _function("p_level")
    for name in COLUMNS:
        op.execute(f"ALTER TABLE fact.decennial_area DROP COLUMN IF EXISTS {name}")
