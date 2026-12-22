"""IRS SOI congressional-district Connector: parsing rules and the database contract (Story 10.9)."""

from __future__ import annotations

import hashlib
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import irs_soi as soi
from opendiscourse_research.ingestion.connector import run_connector

HEAD = "STATEFIPS,STATE,CONG_DISTRICT,agi_stub,N1,A00100"


def _csv(path: Path, rows: list[str], head: str = HEAD) -> Path:
    path.write_text("\n".join([head, *rows]) + "\n", encoding="utf-8")
    return path


def _guide(path: Path, congress: str = "118") -> Path:
    # Word splits text into runs; the digits of the Congress number arrive in separate runs.
    runs = "".join(f"<w:t>{c}</w:t>" for c in congress)
    body = f"<w:p><w:t>District boundaries are based on the </w:t>{runs}<w:t>th Congress.</w:t></w:p>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document>{body}</w:document>")
    return path


def test_guide_congress_is_read_from_split_runs(tmp_path: Path) -> None:
    assert soi.guide_congress(_guide(tmp_path / "g.docx", "118")) == 118
    with zipfile.ZipFile(tmp_path / "x.docx", "w") as z:
        z.writestr("word/document.xml", "<w:document><w:t>no statement</w:t></w:document>")
    with pytest.raises(soi.SoiError, match="does not state"):
        soi.guide_congress(tmp_path / "x.docx")


def test_classifies_national_state_total_and_at_large(tmp_path: Path) -> None:
    rows = ["00,US,00,0,100,1", "01,AL,00,0,50,1", "01,AL,01,0,20,1", "01,AL,02,0,30,1", "02,AK,00,0,5,1"]
    _, parsed = soi.read_csv(_csv(tmp_path / "a.csv", rows))
    soi.classify(parsed)
    kinds = {(r["state"], r["code"]): r["kind"] for r in parsed}
    assert kinds == {("00", "00"): "national", ("01", "00"): "state_total", ("01", "01"): "district",
                     ("01", "02"): "district", ("02", "00"): "district"}


def test_bad_inputs_fail(tmp_path: Path) -> None:
    with pytest.raises(soi.SoiError, match="non-numeric"):
        soi.read_csv(_csv(tmp_path / "b.csv", ["01,AL,01,0,abc,1"]))
    with pytest.raises(soi.SoiError, match="expected 6"):
        soi.read_csv(_csv(tmp_path / "c.csv", ["01,AL,01,0,1"]))
    with pytest.raises(soi.SoiError, match="leading columns"):
        soi.read_csv(_csv(tmp_path / "d.csv", ["1,2,3,4,5,6"], head="A,B,C,D,N1,A00100"))
    with pytest.raises(soi.SoiError, match="duplicate or malformed"):
        soi.read_csv(_csv(tmp_path / "e.csv", ["01,AL,01,0,1,1"], head="STATEFIPS,STATE,CONG_DISTRICT,agi_stub,N1,N1"))
    _, dup = soi.read_csv(_csv(tmp_path / "f.csv", ["01,AL,01,0,1,1", "01,AL,01,0,2,2"]))
    with pytest.raises(soi.SoiError, match="duplicate row"):
        soi.classify(dup)
    _, bad = soi.read_csv(_csv(tmp_path / "g.csv", ["01,AL,01,11,1,1"]))
    with pytest.raises(soi.SoiError, match="bracket"):
        soi.classify(bad)


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.fixture
def _clean(database: None) -> Iterator[None]:
    yield
    with connect() as conn:
        conn.execute("DELETE FROM fact.irs_soi_district_value")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'irs.soi_congressional'")
        conn.commit()


def _fake_download(files: dict[str, Path]):
    def download(url: str, dest: Path, *, kind: str) -> tuple[int, str]:
        payload = files[kind].read_bytes()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        return len(payload), hashlib.sha256(payload).hexdigest()

    return download


def _districts(n: int) -> list[str]:
    rows = ["00,US,00,0,1000,1"]
    for state in range(1, n + 1):
        sf = f"{state:02d}"
        rows += [f"{sf},S{sf},00,0,10,1", f"{sf},S{sf},01,0,5,1", f"{sf},S{sf},02,0,5,1"]
    return rows


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_load_is_idempotent_and_keyed_by_congress(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(soi.IrsSoiConnector, "validate", lambda self, ctx: ctx)  # real file has 436 districts
    files = {"csv": _csv(tmp_path / "s.csv", _districts(3)), "docx": _guide(tmp_path / "g.docx")}
    monkeypatch.setattr(soi.provider, "download", _fake_download(files))
    first = soi.IrsSoiConnector(retain_dir=tmp_path / "keep")
    run_connector(first)
    assert (first.result["parsed"], first.result["inserted"], first.result["congress"]) == (20, 20, 118)
    second = soi.IrsSoiConnector(retain_dir=tmp_path / "keep")
    run_connector(second)
    assert (second.result["inserted"], second.result["existing"]) == (0, 20)
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM fact.irs_soi_district_value WHERE state_fips='02' AND district_code='01' AND variable='N1'"
        ).fetchone()
        kinds = {r["row_kind"]: r["n"] for r in conn.execute("SELECT row_kind, count(*) AS n FROM fact.irs_soi_district_value GROUP BY 1")}
    assert (row["value"], row["congress"], row["tax_year"], row["source_ordinal"]) == (5.0, 118, 2023, 7)
    assert kinds == {"national": 2, "state_total": 6, "district": 12}


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_wrong_congress_and_wrong_district_count_load_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = {"csv": _csv(tmp_path / "s.csv", _districts(3)), "docx": _guide(tmp_path / "g.docx", "117")}
    monkeypatch.setattr(soi.provider, "download", _fake_download(files))
    with pytest.raises(soi.SoiError, match="117th Congress"):
        run_connector(soi.IrsSoiConnector(retain_dir=tmp_path / "keep"))
    files["docx"] = _guide(tmp_path / "g2.docx")
    with connect() as conn:  # the 117th-Congress guide was retained; drop it so the second run fetches a new one
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'irs.soi_congressional'")
        conn.commit()
    with pytest.raises(soi.SoiError, match="expected 436 districts"):
        run_connector(soi.IrsSoiConnector(retain_dir=tmp_path / "keep2"))
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.irs_soi_district_value").fetchone()["n"] == 0



def test_every_release_points_at_its_own_year() -> None:
    assert sorted(soi.provider.RELEASES) == [2018, 2019, 2020, 2021, 2022, 2023]
    assert soi.provider.RELEASES[2018]["csv"].endswith("/18incd.csv") and soi.provider.RELEASES[2018]["congress"] == 116
    with pytest.raises(ValueError, match="2017 is not approved"):
        soi.IrsSoiConnector(tax_year=2017)
