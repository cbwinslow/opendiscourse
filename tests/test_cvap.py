"""CVAP Connector: parsing rules and the database contract (Story 10.7)."""

from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import cvap
from opendiscourse_research.ingestion.connector import run_connector

CD_HEADER = "geoname,lntitle,geoid,lnnumber,tot_est,tot_moe,adu_est,adu_moe,cit_est,cit_moe,cvap_est,cvap_moe"
TITLES = ["Total", "Not Hispanic or Latino"] + [f"Group {i}" for i in range(3, 14)]


def _csv(prefix: str, geoid: str, scale: int = 1, skip_line: int | None = None) -> str:
    rows = [CD_HEADER]
    for n, title in enumerate(TITLES, start=1):
        if n == skip_line:
            continue
        rows.append(f'"Place",{title},{prefix}{geoid},{n},{100 * scale + n},1,{80 * scale + n},2,{90 * scale + n},3,{70 * scale + n},4')
    return "\n".join(rows) + "\n"


def _zip(skip_line: int | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("CD.csv", _csv("5001900US", "9901", skip_line=skip_line))
        z.writestr("SLDUC.csv", _csv("610U900US", "99001"))
        z.writestr("SLDLC.csv", _csv("620L900US", "99002"))
        z.writestr("Tract.csv", "ignored,only,evidence\n")
    return buf.getvalue()


def test_number_parsing() -> None:
    assert cvap.number("12") == 12.0 and cvap.number("") is None
    with pytest.raises(cvap.CvapError):
        cvap.number("N/A")


def test_incomplete_geography_is_rejected() -> None:
    with zipfile.ZipFile(io.BytesIO(_zip(skip_line=5))) as z:
        rows = cvap.read_layer(z, "CD.csv")
    with pytest.raises(cvap.CvapError, match="lack some"):
        cvap.check_complete("CD.csv", rows)


def test_read_layer_maps_values_in_order() -> None:
    with zipfile.ZipFile(io.BytesIO(_zip())) as z:
        rows = cvap.read_layer(z, "CD.csv")
    first = rows[0]
    assert first["geoid"] == "9901" and first["line"] == 1 and first["ordinal"] == 2
    assert first["values"] == [101.0, 1.0, 81.0, 2.0, 91.0, 3.0, 71.0, 4.0]


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


GEOS = (("congressional_district", "9901"), ("sldu", "99001"), ("sldl", "99002"))


def _seed_geographies(vintage: int = 2024) -> None:
    with connect() as conn:
        for gtype, geoid in GEOS:
            g = conn.execute(
                "INSERT INTO core.geography (geography_type, geoid) VALUES (%s, %s) RETURNING geography_id", (gtype, geoid)
            ).fetchone()
            art = conn.execute("SELECT artifact_id FROM ingest.artifact LIMIT 1").fetchone()
            if art is None:
                art = conn.execute(
                    "INSERT INTO ingest.artifact (dataset_id, remote_url, local_path, artifact_key, status) "
                    "VALUES ('census.cvap', 'x', 'virtual://seed', 'seed', 'downloaded') RETURNING artifact_id"
                ).fetchone()
            conn.execute(
                "INSERT INTO core.geography_boundary (geography_id, boundary_vintage, geom, source_artifact_id) "
                "VALUES (%s, %s, ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 0))', 4326), %s)",
                (g["geography_id"], vintage, art["artifact_id"]),
            )
        conn.commit()


@pytest.fixture
def _clean(database: None) -> Iterator[None]:
    yield
    with connect() as conn:
        conn.execute("DELETE FROM fact.cvap_estimate")
        conn.execute("DELETE FROM core.geography_boundary WHERE geography_id IN (SELECT geography_id FROM core.geography WHERE geoid IN ('9901','99001','99002'))")
        conn.execute("DELETE FROM core.geography WHERE geoid IN ('9901','99001','99002')")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'census.cvap'")
        conn.commit()


def _fake_download(payload: bytes):
    def download(url: str, dest: Path) -> tuple[int, str]:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        return len(payload), hashlib.sha256(payload).hexdigest()

    return download


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_loads_three_layers_with_provenance_and_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed_geographies()
    monkeypatch.setattr(cvap.provider, "download", _fake_download(_zip()))
    first = cvap.CvapConnector(retain_dir=tmp_path)
    run_connector(first)
    assert (first.result["parsed"], first.result["inserted"]) == (39, 39)
    second = cvap.CvapConnector(retain_dir=tmp_path)
    run_connector(second)
    assert (second.result["inserted"], second.result["existing"]) == (0, 39)
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM fact.cvap_estimate e JOIN core.geography g USING (geography_id) "
            "WHERE g.geoid = '9901' AND e.line_number = 1"
        ).fetchone()
        n = conn.execute("SELECT count(*) AS n FROM fact.cvap_estimate WHERE boundary_id IS NOT NULL AND source_artifact_id IS NOT NULL").fetchone()["n"]
    assert row["cvap_estimate"] == 71.0 and row["cvap_moe"] == 4.0 and row["total_estimate"] == 101.0
    assert str(row["period_start"]) == "2020-01-01" and row["source_member"] == "CD.csv" and row["source_ordinal"] == 2
    assert n == 39


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_district_without_boundary_fails_and_loads_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed_geographies(vintage=2023)
    monkeypatch.setattr(cvap.provider, "download", _fake_download(_zip()))
    with pytest.raises(cvap.CvapError, match="no 2024 boundary"):
        run_connector(cvap.CvapConnector(retain_dir=tmp_path))
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.cvap_estimate").fetchone()["n"] == 0


@pytest.mark.db
def test_unapproved_release_is_refused() -> None:
    with pytest.raises(ValueError, match="not approved"):
        cvap.CvapConnector(release=2019)
