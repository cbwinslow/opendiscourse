"""Link Connecticut's old counties, tracts and block groups to the nine planning regions that replaced its counties.

From 2022 the Census Bureau codes Connecticut by region: tract 09001010101 became 09190010101. Its file
``acs22_cousub22_blkgrp20_st09.txt`` puts every block group of the 2020 census into the towns of 2022, whose code
starts with the region. Each old area is therefore linked by the published overlap, not by comparing codes.

The links are rows of ``core.geography_crosswalk`` from vintage 2020 to 2022, without a weight: the land and water
areas in square metres are kept as evidence, as for the district files. Nearly every tract has one successor; the
water-only tracts and one sliver of 160 square metres have two.
"""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..db import connect
from ..files import DamagedFileError
from ..repositories.artifacts import require_current_artifact
from .bulk import ArtifactSpec, download_retrying
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "census.redistricting_relationship"
URL = "https://www2.census.gov/geo/docs/maps-data/data/rel2022/acs22_cousub22_blkgrp20_st09.txt"
OLD_VINTAGE, NEW_VINTAGE = 2020, 2022
FAMILY = "connecticut_regions"
#: Length of the code of each kind of area, state and county included.
LENGTHS = {"county": 5, "tract": 11, "block_group": 12}
_COLUMNS = {"GEOID_COUSUB_22", "GEOID_BLKGRP_20", "AREALAND_PART", "AREAWATER_PART"}
Link = tuple[str, str, str]


def read_links(path: Path) -> tuple[dict[Link, tuple[int, int]], int]:
    """(kind, old code, new code) to land and water area, and the number of lines read. A town's part of a block group is one line."""
    land: Counter[Link] = Counter()
    water: Counter[Link] = Counter()
    lines = 0
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, delimiter="|")
        if missing := _COLUMNS - set(reader.fieldnames or ()):
            raise DamagedFileError(f"{path.name} lacks {sorted(missing)}")
        for lines, row in enumerate(reader, 1):
            town, old = row["GEOID_COUSUB_22"] or "", row["GEOID_BLKGRP_20"] or ""
            if not (town.startswith("091") and len(town) == 10 and old.startswith("090") and len(old) == 12):
                raise DamagedFileError(f"{path.name} line {lines + 1}: unexpected codes {town!r} and {old!r}")
            new = town[:5] + old[5:]
            for kind, length in LENGTHS.items():
                land[kind, old[:length], new[:length]] += int(row["AREALAND_PART"])
                water[kind, old[:length], new[:length]] += int(row["AREAWATER_PART"])
    if not lines:
        raise DamagedFileError(f"{path.name} is empty")
    return {link: (land[link], water[link]) for link in land}, lines


class ConnecticutRegionsConnector(BaseConnector):
    """Download the Census file, link the areas and read the links back before committing. A rerun changes nothing."""

    source_id = SOURCE_ID

    def __init__(self, *, fetch: Callable[..., Path] = download_retrying) -> None:
        super().__init__()
        self._fetch = fetch

    def run_parameters(self) -> dict[str, Any]:
        return {"family": FAMILY}

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        run = self.start_run()
        spec = ArtifactSpec(self.source_id, f"{FAMILY}:{NEW_VINTAGE}", URL, f"relationship/{NEW_VINTAGE}/{URL.rsplit('/', 1)[-1]}",
                            metadata={"family": FAMILY})
        links, lines = read_links(self._fetch(spec))
        artifact = require_current_artifact(spec.artifact_key, label="Connecticut regions", dataset_id=self.source_id)
        with connect() as conn:
            added = self._add_areas(conn, links)
            conn.execute("DELETE FROM core.geography_crosswalk WHERE source_dataset_id = %s AND metadata->>'family' = %s", (self.source_id, FAMILY))
            with conn.cursor() as cur:
                cur.executemany(
                    """INSERT INTO core.geography_crosswalk (from_geography_id, to_geography_id, from_vintage, to_vintage, method, weight_type,
                         source_dataset_id, source_artifact_id, metadata)
                       SELECT o.geography_id, n.geography_id, %s, %s, 'relationship', 'none', %s, %s, %s
                       FROM core.geography o, core.geography n
                       WHERE o.geography_type = %s AND o.geoid = %s AND n.geography_type = %s AND n.geoid = %s""",
                    [(OLD_VINTAGE, NEW_VINTAGE, self.source_id, artifact["artifact_id"],
                      Jsonb({"family": FAMILY, "overlap_kind": kind, "land_part": land, "water_part": water}), kind, old, kind, new)
                     for (kind, old, new), (land, water) in links.items()],
                )
            stored = {(r["kind"], r["old"], r["new"]): (r["land"], r["water"]) for r in conn.execute(
                """SELECT o.geography_type AS kind, o.geoid AS old, n.geoid AS new, (x.metadata->>'land_part')::bigint AS land, (x.metadata->>'water_part')::bigint AS water
                   FROM core.geography_crosswalk x JOIN core.geography o ON o.geography_id = x.from_geography_id JOIN core.geography n ON n.geography_id = x.to_geography_id
                   WHERE x.source_dataset_id = %s AND x.metadata->>'family' = %s""", (self.source_id, FAMILY))}
            if stored != links:
                raise RuntimeError(f"stored links differ from the file ({len(stored)} of {len(links)}); nothing was changed")
        counts = Counter(kind for kind, _, _ in links)
        run.record_count = len(links)
        run.record_target("core.geography_crosswalk", FAMILY, parsed=lines, inserted=len(links))
        self.result = {"lines_read": lines, "links": dict(sorted(counts.items())), "places_added": added, "every_link_matches_source": True}
        return ctx

    @staticmethod
    def _add_areas(conn: Any, links: dict[Link, tuple[int, int]]) -> int:
        """Rows for areas the place list lacks, so that this load does not depend on another one having run first."""
        areas = sorted({(kind, code) for kind, old, new in links for code in (old, new)})
        return len(conn.execute(
            """INSERT INTO core.geography (geography_type, geoid, state_fips, county_fips)
               SELECT kind, code, left(code, 2), substr(code, 3, 3) FROM unnest(%s::text[], %s::text[]) AS a (kind, code)
               ON CONFLICT (geography_type, geoid) DO NOTHING RETURNING 1 AS added""",
            ([kind for kind, _ in areas], [code for _, code in areas])).fetchall())
