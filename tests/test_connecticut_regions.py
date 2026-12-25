"""Connecticut's old counties, tracts and block groups linked to its nine regions by the published overlap."""

from __future__ import annotations

from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.artifact_storage import retained_path
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import connecticut_regions as cr
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.repositories.legislation import register_artifact

HEADER = "OID_COUSUB_22|GEOID_COUSUB_22|NAMELSAD_COUSUB_22|OID_BLKGRP_20|GEOID_BLKGRP_20|AREALAND_PART|AREAWATER_PART"
#: One block group split between two towns of a region, one next to it, and a water tract that lies in two regions.
LINES = ["1|0911001080|Andover town|2|090135281001|70|6", "1|0911078250|Vernon town|2|090135281001|30|0", "1|0911001080|Andover town|2|090135281002|12|0",
         "1|0912008070|Bridgeport town|2|090019900000|0|230", "1|0919018430|Darien town|2|090019900000|0|194"]


def _file(folder: Path, lines: list[str], header: str = HEADER) -> Path:
    path = folder / "links.txt"
    path.write_text("\ufeff" + "\n".join([header, *lines]) + "\n", encoding="utf-8", newline="\n")
    return path


@pytest.fixture
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


def _load(path: Path) -> dict[str, object]:
    def fetch(spec: cr.ArtifactSpec) -> Path:
        content = path.read_bytes()
        digest = sha256(content).hexdigest()
        kept = retained_path(path, digest)
        kept.write_bytes(content)
        register_artifact(spec.dataset_id, spec.url, str(kept), spec.artifact_key, status="downloaded", checksum_sha256=digest, bytes_downloaded=len(content))
        return kept

    connector = cr.ConnecticutRegionsConnector(fetch=fetch)
    run_connector(connector)
    return connector.result


def _tracts() -> list[tuple[object, ...]]:
    with connect() as conn:
        return [tuple(r.values()) for r in conn.execute(
            """SELECT o.geoid AS old, n.geoid AS new, x.from_vintage, x.to_vintage, x.weight_type, x.weight, x.metadata->'land_part' AS land, x.metadata->'water_part' AS water
               FROM core.geography_crosswalk x JOIN core.geography o ON o.geography_id = x.from_geography_id JOIN core.geography n ON n.geography_id = x.to_geography_id
               WHERE o.geography_type = 'tract' ORDER BY 1, 2""")]


def test_parts_are_added_up_and_unexpected_files_refused(tmp_path: Path) -> None:
    links, lines = cr.read_links(_file(tmp_path, LINES))
    assert lines == 5 and links["block_group", "090135281001", "091105281001"] == (100, 6)
    assert links["tract", "09013528100", "09110528100"] == (112, 6) and links["county", "09013", "09110"] == (112, 6)
    for bad, header in ((["1|0900101080|x|2|090135281001|1|1"], HEADER), (["1|0911001080|x|2|360135281001|1|1"], HEADER), ([], HEADER), (LINES, "A|B")):
        with pytest.raises(DamagedFileError):
            cr.read_links(_file(tmp_path, bad, header))


@pytest.mark.db
def test_links_are_stored_once_and_follow_a_corrected_file(database: None, tmp_path: Path) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO core.geography (geography_type, geoid, state_fips, county_fips) VALUES ('tract', '09013528100', '09', '013')")
    result = _load(_file(tmp_path, LINES))
    # Old and new: 5 tracts, 7 block groups and 5 counties or regions, less the tract that was there.
    assert result["links"] == {"block_group": 4, "county": 3, "tract": 3} and result["places_added"] == 17 - 1
    expected = [("09001990000", "09120990000", 2020, 2022, "none", None, 0, 230), ("09001990000", "09190990000", 2020, 2022, "none", None, 0, 194),
                ("09013528100", "09110528100", 2020, 2022, "none", None, 112, 6)]
    assert _tracts() == expected
    assert _load(_file(tmp_path, LINES))["places_added"] == 0 and _tracts() == expected
    _load(_file(tmp_path, LINES[:3]))
    assert _tracts() == expected[2:]


@pytest.mark.db
def test_a_difference_leaves_the_old_links(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _load(_file(tmp_path, LINES))
    before = _tracts()
    monkeypatch.setattr(cr.ConnecticutRegionsConnector, "_add_areas", staticmethod(lambda conn, links: 0))
    with pytest.raises(RuntimeError, match="differ from the file"):
        _load(_file(tmp_path, [*LINES, "1|0911001080|Andover town|2|090135299001|5|0"]))
    assert _tracts() == before
