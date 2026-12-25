"""Let ``fact.decennial_numbers`` read the 2020 census for the districts of a later Congress.

The files of the 118th and 119th Congress repeat every table of the 2020 census for new district lines. Their
tables stand beside those of the census, so a field name no longer says by itself which of them is meant: the new
last argument does, and without it the answer is the census as before.

Revision ID: b6e2d9c4f173
Revises: c9d1f4a7e325
"""

from __future__ import annotations

from alembic import op

revision = "b6e2d9c4f173"
down_revision = "c9d1f4a7e325"
branch_labels = None
depends_on = None

COMMENT = ("One published figure, such as P0010001, for every whole area of one level (040 state, 050 county, 140 tract, 150 block group, 100 block), "
           "for the country or one state by its two-digit code")


def _function(congress: bool) -> None:
    argument = ", p_congress integer DEFAULT NULL" if congress else ""
    product = " AND CASE WHEN p_congress IS NULL THEN t.product NOT LIKE 'decennial_cd%' ELSE t.product = 'decennial_cd' || p_congress END" if congress else ""
    # Among the ten million area numbers of a state the census has the first five million and each later Congress one million.
    lines = (" AND CASE WHEN p_congress IS NULL THEN a.area_no % 10000000 < 5000000 ELSE a.area_no % 10000000 / 1000000 = p_congress - 113 END") if congress else ""
    refuse = """
            IF low IS NULL AND p_congress IS NOT NULL THEN
                RAISE EXCEPTION 'the districts of Congress % have no areas of level %', p_congress, p_level
                    USING HINT = 'Its levels are 500 to 560 and 610 to 649; leave the Congress out for every other area.';
            END IF;""" if congress else ""
    op.execute(
        f"""
        CREATE FUNCTION fact.decennial_numbers(p_field text, p_year integer, p_level text, p_state text DEFAULT NULL{argument})
        RETURNS TABLE (geoid text, name text, figure double precision)
        LANGUAGE plpgsql STABLE AS $$
        DECLARE k integer; n smallint; low integer; high integer; printed text := CASE WHEN p_year = 2000 AND p_level = '100' THEN '101' ELSE p_level END;
        BEGIN
            SELECT f.table_key, f.position INTO k, n FROM fact.decennial_field f JOIN fact.decennial_table t USING (table_key)
            WHERE t.census_year = p_year AND f.field_id = p_field{product};
            IF n IS NULL THEN
                RAISE EXCEPTION 'no field % in the loaded % census', p_field, p_year;
            END IF;
            -- Areas of one level or state stand close together, so the range lets a compressed table skip the rest.
            SELECT min(a.area_no), max(a.area_no) INTO low, high FROM fact.decennial_area a
            WHERE a.census_year = p_year AND a.sumlev = printed AND a.geocomp = '00' AND (p_state IS NULL OR a.state = p_state){lines};{refuse}
            RETURN QUERY EXECUTE
                'SELECT a.geoid, a.name, v.figures[$1] FROM fact.decennial_area a JOIN fact.decennial_value v USING (area_no) '
                'WHERE a.census_year = $2 AND a.sumlev = $3 AND a.geocomp = ''00'' AND ($4 IS NULL OR a.state = $4) '
                'AND v.table_key = $5 AND v.area_no BETWEEN $6 AND $7'
                USING n, p_year, printed, p_state, k, low, high;
        END $$
        """
    )
    note = "; the last argument (118 or 119) reads the 2020 census for the districts of that Congress" if congress else ""
    op.execute(f"COMMENT ON FUNCTION fact.decennial_numbers IS '{COMMENT}{note}'")


def upgrade() -> None:
    """Replace the function; a second one beside it would make every call with four arguments ambiguous."""
    op.execute("DROP FUNCTION fact.decennial_numbers(text, integer, text, text)")
    op.execute("DROP FUNCTION IF EXISTS fact.decennial_numbers(text, integer, text, text, integer)")  # an adopted database without a revision can have it already
    _function(True)


def downgrade() -> None:
    """Drop the districts of later Congresses, which the older function would mix with the census, and restore it."""
    for number, first in ((118, 5_000_000), (119, 6_000_000)):
        op.execute(f"DELETE FROM fact.decennial_value WHERE table_key IN (SELECT table_key FROM fact.decennial_table WHERE product = 'decennial_cd{number}')")
        op.execute(f"DELETE FROM fact.decennial_table WHERE product = 'decennial_cd{number}'")
        op.execute(f"DELETE FROM fact.decennial_area WHERE census_year = 2020 AND area_no % 10000000 >= {first} AND area_no % 10000000 < {first + 1_000_000}")
    op.execute("DROP FUNCTION fact.decennial_numbers(text, integer, text, text, integer)")
    _function(False)
