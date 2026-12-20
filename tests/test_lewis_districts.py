"""Historical congressional district boundaries Connector (Wave 1)."""

from __future__ import annotations

import hashlib
import zipfile
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import lewis_districts as ld
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers import lewis_districts as provider


def test_congress_start_dates() -> None:
    assert ld.congress_start(1) == date(1789, 3, 4)
    assert ld.congress_start(73) == date(1933, 3, 4)
    assert ld.congress_start(74) == date(1935, 1, 3)
    assert ld.congress_start(118) == date(2023, 1, 3)


@pytest.mark.parametrize(
    ("state", "district", "expected"),
    [("06", 13, "0613"), ("02", 0, "0200"), ("06", 5.0, "0605"), ("07", -1, "07n1")],
)
def test_district_key(state: str, district: object, expected: str) -> None:
    assert ld.district_key(state, district) == expected


@pytest.mark.parametrize(("state", "district"), [("", 1), ("6", 1), ("06", "x"), ("06", 100)])
def test_bad_district_keys_fail(state: str, district: object) -> None:
    with pytest.raises(ld.DistrictFileError):
        ld.district_key(state, district)


def test_state_comes_from_the_id_and_must_agree_with_statefp() -> None:
    assert ld.state_fips_of({"ID": "006118118013", "STATEFP": None}) == "06"
    assert ld.state_fips_of({"ID": "013008008-01"}) == "13"
    with pytest.raises(ld.DistrictFileError):
        ld.state_fips_of({"ID": "006118118013", "STATEFP": "08"})
    with pytest.raises(ld.DistrictFileError):
        ld.state_fips_of({"ID": "short"})


def test_unapproved_congress_refused() -> None:
    with pytest.raises(ValueError, match="119th"):
        ld.LewisDistrictsConnector(congresses=[119])


def _zip(tmp: Path, rows: list[tuple[str, float, str]]) -> Path:
    gpd = pytest.importorskip("geopandas")
    pytest.importorskip("pyogrio")
    from shapely.geometry import box

    frame = gpd.GeoDataFrame(
        {
            "STATENAME": ["X"] * len(rows),
            "DISTRICT": [r[1] for r in rows],
            "ID": [r[0] for r in rows],
            "STATEFP": [r[2] for r in rows],
            "geometry": [box(-100 + i, 30, -99 + i, 31) for i in range(len(rows))],
        },
        crs="EPSG:4269",
    )
    shp = tmp / "shp"
    shp.mkdir()
    frame.to_file(shp / "districts118.shp")
    out = tmp / "districts118.zip"
    with zipfile.ZipFile(out, "w") as z:
        for f in shp.iterdir():
            z.write(f, f.name)
    return out


def test_read_districts_and_duplicate_keys(tmp_path: Path) -> None:
    good = _zip(tmp_path, [("099118118001", 1.0, "99"), ("099118118002", 2.0, "99")])
    assert [r["geoid"] for r in ld.read_districts(good)] == ["9901", "9902"]
    dup_dir = tmp_path / "d"
    dup_dir.mkdir()
    dup = _zip(dup_dir, [("099118118001", 1.0, "99"), ("099118118001", 1.0, "99")])
    with pytest.raises(ld.DistrictFileError, match="duplicate"):
        ld.read_districts(dup)


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.fixture
def _clean(database: None) -> Iterator[None]:
    yield
    with connect() as conn:
        conn.execute("DELETE FROM core.geography_boundary WHERE geography_id IN (SELECT geography_id FROM core.geography WHERE geoid IN ('9901','9902'))")
        conn.execute("DELETE FROM core.geography WHERE geoid IN ('9901','9902')")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'ucla.lewis_districts'")
        conn.commit()


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_load_is_idempotent_and_dated_by_congress(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = _zip(tmp_path, [("099118118001", 1.0, "99"), ("099118118002", 2.0, "99")])
    data = src.read_bytes()
    monkeypatch.setattr(provider, "list_assets", lambda: {118: {"name": "districts118.zip", "url": "https://example.test/d.zip", "size": len(data)}})

    def fake_download(url: str, dest: Path, **kw: object) -> tuple[int, str]:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return len(data), hashlib.sha256(data).hexdigest()

    monkeypatch.setattr(provider, "download", fake_download)
    first = ld.LewisDistrictsConnector(congresses=[118], retain_dir=tmp_path / "lake")
    run_connector(first)
    assert first.result["boundaries_inserted"] == 2
    second = ld.LewisDistrictsConnector(congresses=[118], retain_dir=tmp_path / "lake")
    run_connector(second)
    assert second.result["boundaries_inserted"] == 0
    with connect() as conn:
        row = conn.execute(
            "SELECT b.boundary_vintage, b.valid_from, b.valid_to, ST_SRID(b.geom) AS srid FROM core.geography g "
            "JOIN core.geography_boundary b USING (geography_id) WHERE g.geoid = '9901'"
        ).fetchone()
    assert (row["boundary_vintage"], row["valid_from"], row["valid_to"], row["srid"]) == (2023, date(2023, 1, 3), date(2025, 1, 3), 4326)
