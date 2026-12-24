"""LODES Connector: aggregation rules and the database contract (Story 10.10)."""

from __future__ import annotations

import gzip
import hashlib
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import lodes
from opendiscourse_research.ingestion.connector import run_connector

XWALK = "tabblk2020,stcd119\n990010001001000,9901\n990010001001001,9901\n990010002001000,9902\n"
WAC = "w_geocode,C000,CNS01,createdate\n990010001001000,5,2,20240101\n990010002001000,7,1,20240101\n"
RAC = "h_geocode,C000,CNS01,createdate\n990010001001001,4,1,20240101\n990010002001000,6,3,20240101\n"
OD = "w_geocode,h_geocode,S000,SA01,createdate\n990010002001000,990010001001001,3,1,20240101\n990010001001000,990010001001000,2,0,20240101\n"


def _gz(path: Path, text: str) -> Path:
    path.write_bytes(gzip.compress(text.encode()))
    return path


def _files(tmp: Path, xwalk: str = XWALK, wac: str = WAC) -> dict[str, Path]:
    return {"xwalk": _gz(tmp / "x.gz", xwalk), "wac": _gz(tmp / "w.gz", wac), "rac": _gz(tmp / "r.gz", RAC), "od": _gz(tmp / "o.gz", OD)}


def test_aggregates_to_districts(tmp_path: Path) -> None:
    f = _files(tmp_path)
    blocks = lodes.read_crosswalk(f["xwalk"])
    wac = lodes.aggregate_area(f["wac"], "w_geocode", blocks)
    assert wac[("9901", "C000")] == [5, 1] and wac[("9902", "CNS01")] == [1, 1]
    od = lodes.aggregate_od(f["od"], blocks)
    assert od[("9901", "9902", "S000")] == 3 and od[("9901", "9901", "S000")] == 2


def test_bad_inputs_fail(tmp_path: Path) -> None:
    blocks = lodes.read_crosswalk(_files(tmp_path)["xwalk"])
    with pytest.raises(lodes.LodesError, match="not in the crosswalk"):
        lodes.aggregate_area(_gz(tmp_path / "a.gz", "w_geocode,C000\n999999999999999,1\n"), "w_geocode", blocks)
    with pytest.raises(lodes.LodesError, match="duplicate block"):
        lodes.aggregate_area(_gz(tmp_path / "b.gz", "w_geocode,C000\n990010001001000,1\n990010001001000,1\n"), "w_geocode", blocks)
    with pytest.raises(lodes.LodesError, match="no C000"):
        lodes.aggregate_area(_gz(tmp_path / "c.gz", "w_geocode,X\n990010001001000,1\n"), "w_geocode", blocks)
    with pytest.raises(lodes.LodesError, match="negative"):
        lodes.aggregate_area(_gz(tmp_path / "d.gz", "w_geocode,C000\n990010001001000,-1\n"), "w_geocode", blocks)
    with pytest.raises(lodes.LodesError, match="duplicate crosswalk"):
        lodes.read_crosswalk(_gz(tmp_path / "e.gz", "tabblk2020,stcd119\n1,9901\n1,9901\n"))


def test_unknown_state_and_year_refused() -> None:
    with pytest.raises(ValueError, match="unknown state"):
        lodes.LodesConnector(state="zz")
    with pytest.raises(ValueError, match="not approved"):
        lodes.LodesConnector(year=2001)


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.fixture
def _clean(database: None) -> Iterator[None]:
    yield
    with connect() as conn:
        conn.execute("DELETE FROM fact.lodes_district_flow")
        conn.execute("DELETE FROM fact.lodes_district_measure")
        conn.execute("DELETE FROM core.geography_boundary WHERE geography_id IN (SELECT geography_id FROM core.geography WHERE geoid IN ('9901','9902'))")
        conn.execute("DELETE FROM core.geography WHERE geoid IN ('9901','9902')")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'census.lehd_lodes'")
        conn.commit()


def _seed(vintage: int = 2024, geoids: tuple[str, ...] = ("9901", "9902")) -> None:
    with connect() as conn:
        art = conn.execute(
            "INSERT INTO ingest.artifact (dataset_id, remote_url, local_path, artifact_key, status) "
            "VALUES ('census.lehd_lodes', 'x', 'virtual://seed', 'seed', 'downloaded') RETURNING artifact_id"
        ).fetchone()
        for geoid in geoids:
            g = conn.execute("INSERT INTO core.geography (geography_type, geoid) VALUES ('congressional_district', %s) RETURNING geography_id", (geoid,)).fetchone()
            conn.execute(
                "INSERT INTO core.geography_boundary (geography_id, boundary_vintage, geom, source_artifact_id) "
                "VALUES (%s, %s, ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 0))', 4326), %s)",
                (g["geography_id"], vintage, art["artifact_id"]),
            )
        conn.commit()


def _fake_download(files: dict[str, Path]):
    by_name = {"xwalk": "xwalk", "wac": "wac", "rac": "rac", "od": "od"}

    def download(url: str, dest: Path) -> tuple[int, str]:
        kind = next(k for k in by_name if f"/{k}/" in url or url.endswith("_xwalk.csv.gz") and k == "xwalk")
        payload = files[kind].read_bytes()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        return len(payload), hashlib.sha256(payload).hexdigest()

    return download


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_loads_measures_and_flows_idempotently(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed()
    monkeypatch.setattr(lodes.provider, "download", _fake_download(_files(tmp_path)))
    first = lodes.LodesConnector(retain_dir=tmp_path / "keep")
    run_connector(first)
    assert (first.result["measure_inserted"], first.result["flow_inserted"]) == (8, 4)
    assert (first.result["jobs_workplace"], first.result["jobs_residence"]) == (12, 10)
    second = lodes.LodesConnector(retain_dir=tmp_path / "keep")
    run_connector(second)
    assert (second.result["measure_inserted"], second.result["flow_inserted"]) == (0, 0)
    with connect() as conn:
        row = conn.execute(
            "SELECT m.jobs, m.blocks FROM fact.lodes_district_measure m JOIN core.geography g USING (geography_id) "
            "WHERE g.geoid='9901' AND side='workplace' AND measure='C000'"
        ).fetchone()
    assert (row["jobs"], row["blocks"]) == (5, 1)


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_district_without_boundary_loads_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed(geoids=("9901",))  # 9902 has no boundary
    monkeypatch.setattr(lodes.provider, "download", _fake_download(_files(tmp_path)))
    with pytest.raises(lodes.LodesError, match="no 2024 boundary"):
        run_connector(lodes.LodesConnector(retain_dir=tmp_path / "keep"))
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.lodes_district_measure").fetchone()["n"] == 0


def test_available_years_need_all_three_files(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {
        "wac": "al_wac_S000_JT00_2002.csv.gz al_wac_S000_JT00_2003.csv.gz al_wac_SA01_JT00_2004.csv.gz",
        "rac": "al_rac_S000_JT00_2002.csv.gz al_rac_S000_JT00_2003.csv.gz",
        "od": "al_od_main_JT00_2003.csv.gz al_od_aux_JT00_2002.csv.gz",
    }
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=pages[request.url.path.rstrip("/").rsplit("/", 1)[1]]))
    monkeypatch.setattr(lodes.provider, "client", lambda: httpx.Client(transport=transport))
    assert lodes.provider.available_years("al") == [2003]


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_backfill_skips_held_years_and_reports_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed()
    monkeypatch.setattr(lodes.settings, "data_root", str(tmp_path / "raw"))
    monkeypatch.setitem(lodes.STATE_FIPS, "al", "99")
    monkeypatch.setattr(lodes.provider, "available_years", lambda state: [2003, 2004, 2005])
    good = _fake_download(_files(tmp_path))

    def download(url: str, dest: Path) -> tuple[int, str]:
        if "2004" in url:
            raise ValueError("did not return a gzip file")
        return good(url, dest)

    monkeypatch.setattr(lodes.provider, "download", download)
    first = lodes.backfill(["al"])
    assert (first["loaded"], first["skipped"], list(first["failed"])) == (2, 0, ["al-2004"])
    monkeypatch.setattr(lodes.provider, "download", good)
    second = lodes.backfill(["al"])
    assert (second["loaded"], second["skipped"], second["failed"]) == (1, 2, {})


def test_water_blocks_in_no_district_are_left_out_and_counted_but_never_many() -> None:
    connector = lodes.LodesConnector()
    connector._crosswalk = {"a": "0901", "b": lodes.NO_DISTRICT}
    connector._measures = {(side, (d, "C000")): [jobs, 1] for side in ("workplace", "residence") for d, jobs in (("0901", 1000), (lodes.NO_DISTRICT, 2))}
    connector._flows = {("0901", "0901", "S000"): 900, ("0901", lodes.NO_DISTRICT, "S000"): 2}
    assert connector._drop_blocks_without_district() == {"workplace": 2, "residence": 2}
    assert set(connector._crosswalk.values()) == {"0901"} and len(connector._measures) == 2 and list(connector._flows) == [("0901", "0901", "S000")]
    connector._measures[("workplace", (lodes.NO_DISTRICT, "C000"))] = [500, 1]
    with pytest.raises(lodes.LodesError, match="are in no district"):
        connector._drop_blocks_without_district()


def test_a_file_that_is_cut_short_stops_the_load(tmp_path: Path) -> None:
    path = tmp_path / "x.csv.gz"
    whole = gzip.compress(("tabblk2020,stcd119\n" + "".join(f"{n:015d},0101\n" for n in range(5000))).encode())
    path.write_bytes(whole[: len(whole) // 2])
    with pytest.raises(DamagedFileError):
        lodes.read_crosswalk(path)
