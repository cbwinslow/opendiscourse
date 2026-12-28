#!/usr/bin/env python3
"""Populate reusable geography anchor link tables for EPA TRI and ZIP5 codes.

Uses PostGIS point-in-polygon matching against the latest county and
congressional district boundaries stored in ``core.geography_boundary``.
ZCTA-to-district links are explicitly marked ``zcta_centroid_in_polygon``
because ZIPs/ZCTAs can span multiple counties or congressional districts.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

import psycopg

DEFAULT_DSN = "postgresql:///opendiscourse?port=5434"
ZIP5_RE = re.compile(r"^\d{5}$")


def normalize_zip5(raw: str | None) -> str | None:
    """Extract a validated 5-digit ZIP code prefix, or None if invalid."""
    if not raw:
        return None
    digits = re.sub(r"[^0-9]", "", raw)
    if len(digits) < 5:
        return None
    candidate = digits[:5]
    return candidate if ZIP5_RE.match(candidate) else None


def _latest_vintage(cur: psycopg.Cursor, geography_type: str) -> int:
    cur.execute(
        """
        SELECT max(gb.boundary_vintage)
        FROM core.geography_boundary gb
        JOIN core.geography g ON g.geography_id = gb.geography_id
        WHERE g.geography_type = %s
        """,
        (geography_type,),
    )
    row = cur.fetchone()
    if not row or row[0] is None:
        raise RuntimeError(
            f"No core.geography_boundary rows found for geography_type={geography_type!r}"
        )
    return int(row[0])


def _prepare_boundary_temp_tables(
    cur: psycopg.Cursor, county_vintage: int, cd_vintage: int, zcta_vintage: int
) -> None:
    cur.execute("DROP TABLE IF EXISTS pg_temp._tmp_county_geom")
    cur.execute(
        """
        CREATE TEMP TABLE _tmp_county_geom AS
        SELECT g.geography_id, g.geoid, g.state_fips, gb.boundary_vintage, gb.geom
        FROM core.geography_boundary gb
        JOIN core.geography g ON g.geography_id = gb.geography_id
        WHERE g.geography_type = 'county' AND gb.boundary_vintage = %s
        """,
        (county_vintage,),
    )
    cur.execute("CREATE INDEX ON _tmp_county_geom USING gist (geom)")
    cur.execute("ANALYZE _tmp_county_geom")

    cur.execute("DROP TABLE IF EXISTS pg_temp._tmp_cd_geom")
    cur.execute(
        """
        CREATE TEMP TABLE _tmp_cd_geom AS
        SELECT g.geography_id, g.geoid, gb.boundary_vintage, gb.geom
        FROM core.geography_boundary gb
        JOIN core.geography g ON g.geography_id = gb.geography_id
        WHERE g.geography_type = 'congressional_district' AND gb.boundary_vintage = %s
        """,
        (cd_vintage,),
    )
    cur.execute("CREATE INDEX ON _tmp_cd_geom USING gist (geom)")
    cur.execute("ANALYZE _tmp_cd_geom")

    cur.execute("DROP TABLE IF EXISTS pg_temp._tmp_zcta_centroid")
    cur.execute(
        """
        CREATE TEMP TABLE _tmp_zcta_centroid AS
        SELECT g.geoid AS zip5,
               g.geography_id,
               gb.boundary_vintage,
               ST_PointOnSurface(gb.geom) AS pt
        FROM core.geography_boundary gb
        JOIN core.geography g ON g.geography_id = gb.geography_id
        WHERE g.geography_type = 'zcta' AND gb.boundary_vintage = %s
        """,
        (zcta_vintage,),
    )
    cur.execute("CREATE INDEX ON _tmp_zcta_centroid (zip5)")
    cur.execute("CREATE INDEX ON _tmp_zcta_centroid USING gist (pt)")
    cur.execute("ANALYZE _tmp_zcta_centroid")


def link_epa_tri_facilities(
    cur: psycopg.Cursor, county_vintage: int, cd_vintage: int
) -> tuple[int, int, int]:
    """Upsert unique EPA TRI facility geography links. Returns (total, county_matched, cd_matched)."""
    cur.execute(
        """
        WITH facilities AS (
            SELECT DISTINCT ON (trifid)
                trifid,
                state,
                county,
                zip_code,
                latitude,
                longitude,
                CASE
                    WHEN latitude IS NOT NULL AND longitude IS NOT NULL
                    THEN ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)
                END AS pt
            FROM fact.epa_tri_record
            WHERE trifid IS NOT NULL
            ORDER BY trifid, reporting_year DESC, (latitude IS NOT NULL AND longitude IS NOT NULL) DESC
        )
        INSERT INTO fact.epa_tri_facility_geography (
            trifid, state, county, zip_code, latitude, longitude,
            county_geography_id, county_geoid, county_vintage, state_fips,
            district_geography_id, district_geoid, district_vintage,
            match_method, linked_at
        )
        SELECT
            f.trifid,
            f.state,
            f.county,
            f.zip_code,
            f.latitude,
            f.longitude,
            c.geography_id,
            c.geoid,
            CASE WHEN c.geography_id IS NOT NULL THEN %s END,
            c.state_fips,
            d.geography_id,
            d.geoid,
            CASE WHEN d.geography_id IS NOT NULL THEN %s END,
            CASE
                WHEN f.pt IS NULL THEN 'missing_coords'
                WHEN c.geography_id IS NOT NULL OR d.geography_id IS NOT NULL THEN 'point_in_polygon'
                ELSE 'unmatched'
            END,
            now()
        FROM facilities f
        LEFT JOIN LATERAL (
            SELECT geography_id, geoid, state_fips
            FROM _tmp_county_geom cg
            WHERE f.pt IS NOT NULL AND ST_Covers(cg.geom, f.pt)
            LIMIT 1
        ) c ON true
        LEFT JOIN LATERAL (
            SELECT geography_id, geoid
            FROM _tmp_cd_geom dg
            WHERE f.pt IS NOT NULL AND ST_Covers(dg.geom, f.pt)
            LIMIT 1
        ) d ON true
        ON CONFLICT (trifid) DO UPDATE SET
            state = EXCLUDED.state,
            county = EXCLUDED.county,
            zip_code = EXCLUDED.zip_code,
            latitude = EXCLUDED.latitude,
            longitude = EXCLUDED.longitude,
            county_geography_id = EXCLUDED.county_geography_id,
            county_geoid = EXCLUDED.county_geoid,
            county_vintage = EXCLUDED.county_vintage,
            state_fips = EXCLUDED.state_fips,
            district_geography_id = EXCLUDED.district_geography_id,
            district_geoid = EXCLUDED.district_geoid,
            district_vintage = EXCLUDED.district_vintage,
            match_method = EXCLUDED.match_method,
            linked_at = EXCLUDED.linked_at
        """,
        (county_vintage, cd_vintage),
    )
    cur.execute(
        """
        SELECT count(*),
               count(county_geoid),
               count(district_geoid)
        FROM fact.epa_tri_facility_geography
        """
    )
    row = cur.fetchone()
    assert row is not None
    return int(row[0]), int(row[1]), int(row[2])


def link_zip_anchors(
    cur: psycopg.Cursor, county_vintage: int, cd_vintage: int, zcta_vintage: int
) -> tuple[int, int, int]:
    """Upsert reusable ZIP5 anchor links from DOJ FARA and EPA TRI tables."""
    cur.execute(
        """
        WITH raw_zips AS (
            SELECT left(regexp_replace(zip, '[^0-9]', '', 'g'), 5) AS zip5
            FROM fact.doj_fara_registrant WHERE zip IS NOT NULL
            UNION
            SELECT left(regexp_replace(zip, '[^0-9]', '', 'g'), 5) AS zip5
            FROM fact.doj_fara_foreign_principal WHERE zip IS NOT NULL
            UNION
            SELECT left(regexp_replace(zip, '[^0-9]', '', 'g'), 5) AS zip5
            FROM fact.doj_fara_short_form WHERE zip IS NOT NULL
            UNION
            SELECT left(regexp_replace(zip_code, '[^0-9]', '', 'g'), 5) AS zip5
            FROM fact.epa_tri_record WHERE zip_code IS NOT NULL
        ),
        valid_zips AS (
            SELECT DISTINCT zip5
            FROM raw_zips
            WHERE zip5 ~ '^[0-9]{5}$'
        )
        INSERT INTO fact.zip_geography_anchor (
            zip5, zcta_geography_id, zcta_vintage,
            county_geography_id, county_geoid, county_vintage, state_fips,
            district_geography_id, district_geoid, district_vintage,
            match_method, linked_at
        )
        SELECT
            v.zip5,
            z.geography_id,
            CASE WHEN z.geography_id IS NOT NULL THEN %s END,
            c.geography_id,
            c.geoid,
            CASE WHEN c.geography_id IS NOT NULL THEN %s END,
            c.state_fips,
            d.geography_id,
            d.geoid,
            CASE WHEN d.geography_id IS NOT NULL THEN %s END,
            CASE
                WHEN z.geography_id IS NOT NULL AND (c.geography_id IS NOT NULL OR d.geography_id IS NOT NULL)
                THEN 'zcta_centroid_in_polygon'
                ELSE 'unmatched'
            END,
            now()
        FROM valid_zips v
        LEFT JOIN _tmp_zcta_centroid z ON z.zip5 = v.zip5
        LEFT JOIN LATERAL (
            SELECT geography_id, geoid, state_fips
            FROM _tmp_county_geom cg
            WHERE z.pt IS NOT NULL AND ST_Covers(cg.geom, z.pt)
            LIMIT 1
        ) c ON true
        LEFT JOIN LATERAL (
            SELECT geography_id, geoid
            FROM _tmp_cd_geom dg
            WHERE z.pt IS NOT NULL AND ST_Covers(dg.geom, z.pt)
            LIMIT 1
        ) d ON true
        ON CONFLICT (zip5) DO UPDATE SET
            zcta_geography_id = EXCLUDED.zcta_geography_id,
            zcta_vintage = EXCLUDED.zcta_vintage,
            county_geography_id = EXCLUDED.county_geography_id,
            county_geoid = EXCLUDED.county_geoid,
            county_vintage = EXCLUDED.county_vintage,
            state_fips = EXCLUDED.state_fips,
            district_geography_id = EXCLUDED.district_geography_id,
            district_geoid = EXCLUDED.district_geoid,
            district_vintage = EXCLUDED.district_vintage,
            match_method = EXCLUDED.match_method,
            linked_at = EXCLUDED.linked_at
        """,
        (zcta_vintage, county_vintage, cd_vintage),
    )
    cur.execute(
        """
        SELECT count(*),
               count(county_geoid),
               count(district_geoid)
        FROM fact.zip_geography_anchor
        """
    )
    row = cur.fetchone()
    assert row is not None
    return int(row[0]), int(row[1]), int(row[2])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dsn",
        default=os.environ.get("OPENDISCOURSE_DATABASE_URL", DEFAULT_DSN),
        help="PostgreSQL DSN (defaults to OPENDISCOURSE_DATABASE_URL or local port 5434)",
    )
    args = parser.parse_args(argv)

    with psycopg.connect(args.dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            county_vintage = _latest_vintage(cur, "county")
            cd_vintage = _latest_vintage(cur, "congressional_district")
            zcta_vintage = _latest_vintage(cur, "zcta")
            print(
                f"Using boundary vintages: county={county_vintage}, "
                f"congressional_district={cd_vintage}, zcta={zcta_vintage}"
            )
            _prepare_boundary_temp_tables(cur, county_vintage, cd_vintage, zcta_vintage)
            tri_total, tri_county, tri_cd = link_epa_tri_facilities(
                cur, county_vintage, cd_vintage
            )
            zip_total, zip_county, zip_cd = link_zip_anchors(
                cur, county_vintage, cd_vintage, zcta_vintage
            )
        conn.commit()

    print(
        f"EPA TRI facilities linked: total={tri_total:,}, "
        f"county={tri_county:,}, district={tri_cd:,}"
    )
    print(
        f"ZIP5 anchors linked:       total={zip_total:,}, "
        f"county={zip_county:,}, district={zip_cd:,}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
