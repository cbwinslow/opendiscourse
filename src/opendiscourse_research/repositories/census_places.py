"""Keep ``core.geography`` complete: every Census area that a loaded release publishes has a row there.

Areas get new codes between releases (Connecticut's nine planning regions replaced its counties in 2022, towns
incorporate), so each release adds what it brings. Rows are only added, never changed or removed: older facts
still use the old codes. Which map a code belongs to is recorded in ``core.geography_boundary``, not here.
"""

from __future__ import annotations

from typing import Any

from psycopg import Connection

#: Census summary level to ``geography_type``. Political districts are left out on purpose: their lists come from the
#: map files, and the district reports read every district in ``core.geography`` as one that should have figures.
LEVELS = {
    "040": "state", "050": "county", "060": "county_subdivision", "140": "tract", "150": "block_group", "160": "place", "860": "zcta",
}


def add_acs_places(conn: Connection[Any], release_year: int, window_years: int) -> dict[str, int]:
    """Add the areas of one ACS release that are missing, inside the caller's transaction; returns how many per type.

    Names stay empty, because ``research-db resolve`` alone writes them; a ZCTA's name is its code.
    The published name of every area is in ``fact.acs_area``.
    """
    rows = conn.execute(
        """
        WITH added AS (
          INSERT INTO core.geography (geography_type, geoid, name, state_fips, county_fips)
          SELECT l.geography_type, split_part(a.geo_id, 'US', 2), CASE WHEN l.geography_type = 'zcta' THEN split_part(a.geo_id, 'US', 2) END,
                 CASE WHEN l.geography_type <> 'zcta' THEN a.state END,
                 CASE WHEN l.geography_type IN ('county', 'county_subdivision', 'tract', 'block_group') THEN a.county END
          FROM fact.acs_area a JOIN unnest(%s::text[], %s::text[]) AS l (sumlevel, geography_type) USING (sumlevel)
          WHERE a.release_year = %s AND a.window_years = %s AND a.component = '00'
          ORDER BY 1, 2
          ON CONFLICT (geography_type, geoid) DO NOTHING
          RETURNING geography_type)
        SELECT geography_type, count(*) AS n FROM added GROUP BY 1 ORDER BY 1
        """,
        (list(LEVELS), list(LEVELS.values()), release_year, window_years),
    ).fetchall()
    return {row["geography_type"]: row["n"] for row in rows}
