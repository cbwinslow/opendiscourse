"""County Business Patterns loading: withheld figures are empty, never zero."""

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
from opendiscourse_research.ingestion import cbp_bulk, cbp_load
from opendiscourse_research.repositories.legislation import register_artifact

NEW = "fipstate,fipscty,naics,empflag,emp_nf,emp,qp1_nf,qp1,ap_nf,ap,est"
OLD = "FIPSTATE,FIPSCTY,NAICS,EMPFLAG,EMP,QP1,AP,EST"


def test_years_before_2008_have_no_national_file() -> None:
    assert cbp_bulk.cbp_files(2000) == ("cbp00st.zip", "cbp00co.zip")
    assert "cbp08us.zip" in cbp_bulk.cbp_files(2008)


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


def _load(tmp_path: Path, year: int, lines: list[str]) -> dict[str, dict]:
    yy = f"{year % 100:02d}"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"cbp{yy}co.txt", "\n".join(lines) + "\n")
    checksum = hashlib.sha256(buffer.getvalue()).hexdigest()
    path = tmp_path / f"cbp{yy}co.{checksum}.zip"
    path.write_bytes(buffer.getvalue())
    register_artifact(
        "census.business_patterns", "https://example.test", str(path), f"cbp-{year}-cbp{yy}co",
        checksum_sha256=checksum, bytes_downloaded=len(buffer.getvalue()),
    )
    plan = {"state": "downloaded", "selection": {"release_year": year}, "canonical_load_scope": {"geography_levels": ["county"]}}
    assert cbp_load.stage_cbp(plan) == len(lines) - 1
    cbp_load.load_cbp(plan | {"state": "staged"})
    with connect() as conn:
        return {r["naics"]: r for r in conn.execute("SELECT * FROM fact.business_pattern WHERE release_year = %s", (year,)).fetchall()}


@pytest.mark.db
def test_withheld_figures_load_as_empty_in_both_file_generations(database: None, tmp_path: Path) -> None:
    new = _load(tmp_path, 2010, [NEW, "01,001,11,B,D,0,D,0,D,0,3", "01,001,22,C,S,0,G,40,G,150,5", "01,001,23,,G,0,G,7,H,30,1"])
    figures = {k: (r["employment"], r["first_quarter_payroll"], r["annual_payroll"], r["establishments"]) for k, r in new.items()}
    assert figures == {"11": (None, None, None, 3), "22": (None, 40, 150, 5), "23": (0, 7, 30, 1)}
    assert new["11"]["flags"]["empflag"] == "B" and "empflag" not in new["23"]["flags"]

    old = _load(tmp_path, 2000, [OLD, "01,001,11,A,0,0,0,2", "01,001,22,,12,30,99,4", "01,001,23,,0,5,20,1"])
    assert {k: (r["employment"], r["annual_payroll"]) for k, r in old.items()} == {"11": (None, None), "22": (12, 99), "23": (0, 20)}
