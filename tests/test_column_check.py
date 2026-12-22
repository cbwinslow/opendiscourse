"""Column changes are found by comparing each kept file with the one before it."""

from __future__ import annotations

import gzip
import zipfile
from pathlib import Path

from opendiscourse_research.column_check import columns, compare, family


def _row(path: Path, key: str, version: int = 1) -> dict[str, object]:
    return {"dataset_id": "x.y", "artifact_key": key, "artifact_version": version, "local_path": str(path)}


def test_years_dates_and_two_digit_years_make_one_family() -> None:
    assert family("cbp-2000-cbp00co")[0] == family("cbp-2023-cbp23co")[0]
    assert family("FY2024_All_Contracts_Full_20261218.zip")[0] == family("FY2025_All_Contracts_Full_20270106.zip")[0]
    assert family("govinfo-crec/CREC-1994-01-25")[0] == family("govinfo-crec/CREC-2026-12-18")[0]
    assert family("acs5-2021-b01001")[0] != family("acs5-2021-b01002")[0]


def test_a_header_gives_names_and_a_data_row_gives_a_count() -> None:
    assert columns('"State","Name"') == ("state", "name")
    assert columns("H8CA05035|PELOSI, NANCY|I|1|DEM") == 5


def test_only_the_newest_pair_is_reported_unless_history_is_asked_for(tmp_path: Path) -> None:
    rows = []
    for year, head in ((2020, "id,old"), (2021, "id,b"), (2022, "b,id"), (2023, "id,b,new")):
        path = tmp_path / f"{year}.csv"
        path.write_text(head + "\n1,2\n")
        rows.append(_row(path, f"pep-{year}"))
    report = compare(rows)
    assert [(c["file"], c["added"], c["removed"]) for c in report["changes"]] == [("pep-2023", ["new"], [])]
    assert [c["file"] for c in compare(rows, history=True)["changes"]] == ["pep-2021", "pep-2023"]


def test_tables_inside_zip_and_gz_are_read_and_a_bad_file_is_named(tmp_path: Path) -> None:
    rows = []
    for year, line in ((2022, "1|2|3"), (2024, "1|2|3|4")):
        path = tmp_path / f"{year}.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(f"cn{str(year)[2:]}.txt", line + "\n")
            archive.writestr("readme.txt", "ignored")
        rows.append(_row(path, f"fec-cn-{year}"))
    packed = tmp_path / "a.gz"
    packed.write_bytes(gzip.compress(b"w_geocode,s000\n1,2\n"))
    broken = tmp_path / "broken.zip"
    broken.write_bytes(b"not a zip")
    report = compare([*rows, _row(packed, "lodes8-2022-ak"), _row(broken, "bad-2022")])
    assert report["changes"][0]["column_count"] == [3, 4]
    assert report["tables_checked"] == 3 and len(report["unreadable"]) == 1


def test_an_error_page_saved_as_data_is_reported(tmp_path: Path) -> None:
    page = tmp_path / "t.dat"
    page.write_text("<html><head><title>Request Rejected</title></head></html>")
    report = compare([_row(page, "acs5-2023-b08601")])
    assert "web page, not a table" in report["unreadable"][0]
