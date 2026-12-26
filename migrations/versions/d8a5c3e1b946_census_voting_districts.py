"""Let ``fact.decennial_numbers`` read the voting districts of the 2020 redistricting file.

Its fields have names of their own (``P1_001N``), so the function sees from the name which areas belong to it. Areas
that the census has too are not stored twice; the function then names the census table with the same figures.

Revision ID: d8a5c3e1b946
Revises: b6e2d9c4f173
"""

from __future__ import annotations

from alembic import op

revision = "d8a5c3e1b946"
down_revision = "b6e2d9c4f173"
branch_labels = None
depends_on = None


def _function(redistricting: bool) -> None:
    lines = "WHEN file = 'decennial_pl' THEN a.area_no % 10000000 >= 7000000 " if redistricting else ""
    refuse = """
            IF low IS NULL AND file = 'decennial_pl' THEN
                RAISE EXCEPTION 'the redistricting file adds no areas of level %', p_level
                    USING HINT = 'For areas that the census has too, use its tables with the same figures: P8 for P1, P9 for P2, P10 for P3, P11 for P4, P18 for P5 and H3 for H1.';
            END IF;""" if redistricting else ""
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION fact.decennial_numbers(p_field text, p_year integer, p_level text, p_state text DEFAULT NULL, p_congress integer DEFAULT NULL)
        RETURNS TABLE (geoid text, name text, figure double precision)
        LANGUAGE plpgsql STABLE AS $$
        DECLARE k integer; n smallint; file text; low integer; high integer; printed text := CASE WHEN p_year = 2000 AND p_level = '100' THEN '101' ELSE p_level END;
        BEGIN
            SELECT f.table_key, f.position, t.product INTO k, n, file FROM fact.decennial_field f JOIN fact.decennial_table t USING (table_key)
            WHERE t.census_year = p_year AND f.field_id = p_field
              AND CASE WHEN p_congress IS NULL THEN t.product NOT LIKE 'decennial_cd%' ELSE t.product = 'decennial_cd' || p_congress END;
            IF n IS NULL THEN
                RAISE EXCEPTION 'no field % in the loaded % census', p_field, p_year;
            END IF;
            -- Areas of one level or state stand close together, so the range lets a compressed table skip the rest.
            SELECT min(a.area_no), max(a.area_no) INTO low, high FROM fact.decennial_area a
            WHERE a.census_year = p_year AND a.sumlev = printed AND a.geocomp = '00' AND (p_state IS NULL OR a.state = p_state)
              AND CASE {lines}WHEN p_congress IS NULL THEN a.area_no % 10000000 < 5000000 ELSE a.area_no % 10000000 / 1000000 = p_congress - 113 END;
            IF low IS NULL AND p_congress IS NOT NULL THEN
                RAISE EXCEPTION 'the districts of Congress % have no areas of level %', p_congress, p_level
                    USING HINT = 'Its levels are 500 to 560 and 610 to 649; leave the Congress out for every other area.';
            END IF;{refuse}
            RETURN QUERY EXECUTE
                'SELECT a.geoid, a.name, v.figures[$1] FROM fact.decennial_area a JOIN fact.decennial_value v USING (area_no) '
                'WHERE a.census_year = $2 AND a.sumlev = $3 AND a.geocomp = ''00'' AND ($4 IS NULL OR a.state = $4) '
                'AND v.table_key = $5 AND v.area_no BETWEEN $6 AND $7'
                USING n, p_year, printed, p_state, k, low, high;
        END $$
        """
    )


def upgrade() -> None:
    """Same arguments and answers as before; only the redistricting file is new."""
    _function(True)


def downgrade() -> None:
    """Drop the voting districts, which the older function would not find, and restore it."""
    op.execute("DELETE FROM fact.decennial_value WHERE table_key IN (SELECT table_key FROM fact.decennial_table WHERE product = 'decennial_pl')")
    op.execute("DELETE FROM fact.decennial_table WHERE product = 'decennial_pl'")
    op.execute("DELETE FROM fact.decennial_area WHERE census_year = 2020 AND area_no % 10000000 >= 7000000")
    _function(False)
