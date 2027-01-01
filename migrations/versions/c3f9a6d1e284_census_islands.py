"""Let ``fact.decennial_numbers`` read the 2020 census of the island territories.

American Samoa, Guam, the Northern Mariana Islands and the U.S. Virgin Islands have tables of their own, and the same
table number means something else in each. So the function reads them only when asked for that territory by its state
code (60, 66, 69 or 78), and every other question is answered from the national census as before.

Revision ID: c3f9a6d1e284
Revises: a7d3e9f1c846
"""

from __future__ import annotations

from alembic import op

revision = "c3f9a6d1e284"
down_revision = "a7d3e9f1c846"
branch_labels = None
depends_on = None

ISLANDS = "60, 66, 69, 78"
NOTE = ("One published figure, such as P0010001, for every whole area of one level (040 state, 050 county, 140 tract, 150 block group, 100 block), for the country or one "
        "state by its two-digit code; the last argument (118 or 119) reads the 2020 census for the districts of that Congress")


def _function(islands: bool) -> None:
    territory = ("WHEN p_year = 2020 AND p_state IN ('60', '66', '69', '78') THEN t.product = 'decennial_island_' || "
                 "CASE p_state WHEN '60' THEN 'as' WHEN '66' THEN 'gu' WHEN '69' THEN 'mp' ELSE 'vi' END ") if islands else ""
    others = "WHEN p_congress IS NULL THEN t.product NOT LIKE 'decennial_cd%'" + (" AND t.product NOT LIKE 'decennial_island%'" if islands else "")
    nation = f" AND (p_state IS NOT NULL OR a.area_no / 10000000 NOT IN ({ISLANDS}))" if islands else ""
    hint = (" USING HINT = 'American Samoa, Guam, the Northern Mariana Islands and the U.S. Virgin Islands have tables of their own: name the territory (60, 66, 69 or 78), "
            "and leave its code out for the national census.'") if islands else ""
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION fact.decennial_numbers(p_field text, p_year integer, p_level text, p_state text DEFAULT NULL, p_congress integer DEFAULT NULL)
        RETURNS TABLE (geoid text, name text, figure double precision)
        LANGUAGE plpgsql STABLE AS $$
        DECLARE k integer; n smallint; file text; low integer; high integer; printed text := CASE WHEN p_year = 2000 AND p_level = '100' THEN '101' ELSE p_level END;
        BEGIN
            SELECT f.table_key, f.position, t.product INTO k, n, file FROM fact.decennial_field f JOIN fact.decennial_table t USING (table_key)
            WHERE t.census_year = p_year AND f.field_id = p_field
              AND CASE WHEN p_congress IS NOT NULL THEN t.product = 'decennial_cd' || p_congress {territory}{others} END;
            IF n IS NULL THEN
                RAISE EXCEPTION 'no field % in the loaded % census', p_field, p_year{hint};
            END IF;
            -- Areas of one level or state stand close together, so the range lets a compressed table skip the rest.
            SELECT min(a.area_no), max(a.area_no) INTO low, high FROM fact.decennial_area a
            WHERE a.census_year = p_year AND a.sumlev = printed AND a.geocomp = '00' AND (p_state IS NULL OR a.state = p_state){nation}
              AND CASE WHEN file = 'decennial_pl' THEN a.area_no % 10000000 >= 7000000 WHEN p_congress IS NULL THEN a.area_no % 10000000 < 5000000 ELSE a.area_no % 10000000 / 1000000 = p_congress - 113 END;
            IF low IS NULL AND p_congress IS NOT NULL THEN
                RAISE EXCEPTION 'the districts of Congress % have no areas of level %', p_congress, p_level
                    USING HINT = 'Its levels are 500 to 560 and 610 to 649; leave the Congress out for every other area.';
            END IF;
            IF low IS NULL AND file = 'decennial_pl' THEN
                RAISE EXCEPTION 'the redistricting file adds no areas of level %', p_level
                    USING HINT = 'For areas that the census has too, use its tables with the same figures: P8 for P1, P9 for P2, P10 for P3, P11 for P4, P18 for P5 and H3 for H1.';
            END IF;
            RETURN QUERY EXECUTE
                'SELECT a.geoid, a.name, v.figures[$1] FROM fact.decennial_area a JOIN fact.decennial_value v USING (area_no) '
                'WHERE a.census_year = $2 AND a.sumlev = $3 AND a.geocomp = ''00'' AND ($4 IS NULL OR a.state = $4) '
                'AND v.table_key = $5 AND v.area_no BETWEEN $6 AND $7'
                USING n, p_year, printed, p_state, k, low, high;
        END $$
        """
    )
    op.execute(f"COMMENT ON FUNCTION fact.decennial_numbers IS '{NOTE}{'; codes 60, 66, 69 and 78 read the tables of that island territory' if islands else ''}'")


def upgrade() -> None:
    """Teach the function the four territories."""
    _function(True)


def downgrade() -> None:
    """Drop the territories, which the older function would mix with the census, and restore it."""
    op.execute("DELETE FROM fact.decennial_value WHERE table_key IN (SELECT table_key FROM fact.decennial_table WHERE product LIKE 'decennial_island%')")
    op.execute("DELETE FROM fact.decennial_table WHERE product LIKE 'decennial_island%'")
    op.execute(f"DELETE FROM fact.decennial_area WHERE census_year = 2020 AND area_no / 10000000 IN ({ISLANDS})")
    _function(False)
