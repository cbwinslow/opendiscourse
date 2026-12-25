"""Federal Reserve releases: reading the archives, and replacing only the release that changed."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
from test_national_statistics import Keep, keep, load, query  # noqa: F401

from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import census_files
from opendiscourse_research.ingestion import federal_reserve as fr
from opendiscourse_research.ingestion.census_files import (
    CensusFilesConnector,
    products,
    select_files,
)
from opendiscourse_research.ingestion.national_statistics import published_members
from opendiscourse_research.providers.census import DirectoryEntry

STRUCT = """<Structure xmlns="m" xmlns:s="s"><CodeLists>
<s:CodeList id="CL_FREQ"><s:Code value="9"><s:Description>Business day</s:Description></s:Code></s:CodeList>
<s:CodeList id="CL_UNIT"><s:Code value="Currency"><s:Description>Currency</s:Description></s:Code></s:CodeList>
<s:CodeList id="CL_HOLDER"><s:Code value="ALL"><s:Description>All
   holders</s:Description></s:Code></s:CodeList></CodeLists>
<KeyFamilies>{families}</KeyFamilies></Structure>"""
FAMILY = """<s:KeyFamily id="{0}"><s:Name>Group {0}</s:Name><s:Components><s:Dimension concept="HOLDER" codelist="CL_HOLDER"/>
<s:Dimension concept="FREQ" codelist="CL_FREQ"/><s:Attribute conceptRef="UNIT" codelist="CL_UNIT"/></s:Components></s:KeyFamily>"""
OBS = '<f:Obs OBS_STATUS="A" OBS_VALUE="1.50" TIME_PERIOD="2026-12-01" />'


def series(code: str = "S1", obs: str = OBS, multiplier: str = "1e+09", holder: str = "ALL") -> str:
    return (f'<k:Series CURRENCY="NA" FREQ="9" HOLDER="{holder}" OTHER="x" SERIES_NAME="{code}" UNIT="Currency" UNIT_MULT="{multiplier}">\n<f:Annotations>'
            "<c:Annotation><c:AnnotationType>Short Description</c:AnnotationType><c:AnnotationText>Loans &amp; leases</c:AnnotationText></c:Annotation>"
            "<c:Annotation><c:AnnotationType>Long Description</c:AnnotationType><c:AnnotationText>All loans</c:AnnotationText></c:Annotation></f:Annotations>\n"
            f"{obs}\n</k:Series>")


def archive(path: Path, release: str = "H8", groups: dict[str, str] | None = None) -> Path:
    groups = groups or {"MAIN": series()}
    data = "".join(f'<f:DataSet id="{group}">{text}</f:DataSet>' for group, text in groups.items())
    with ZipFile(path, "w") as zipped:
        zipped.writestr(f"{release}_struct.xml", STRUCT.format(families="".join(map(FAMILY.format, groups))))
        zipped.writestr(f"{release}_data.xml", f'<m:MessageGroup xmlns:m="m" xmlns:f="f" xmlns:k="k" xmlns:c="c">{data}</m:MessageGroup>')
    return path


def read(path: Path) -> list[tuple[str, tuple[Any, ...]]]:
    [member] = [m for m in published_members(path, path.name) if fr.reserve_file(m.name)]
    return [row for _, row in fr.read_reserve(member, 2026)]


def test_a_series_is_read_with_the_meaning_of_its_codes(tmp_path: Path) -> None:
    assert read(archive(tmp_path / "a.zip")) == [
        ("federal_reserve_value", ("H8", "S1", date(2026, 12, 1), Decimal("1.50"), None)),
        ("federal_reserve_series", ("H8", "S1", "Loans & leases", "All loans", "Business day", "Currency", Decimal(1000000000), None)),
        ("federal_reserve_group", ("H8", "MAIN", "S1", "Group MAIN")),
        ("federal_reserve_attribute", ("H8", "S1", "HOLDER", "ALL", "All holders")),
        ("federal_reserve_attribute", ("H8", "S1", "OTHER", "x", None)),
    ]


@pytest.mark.parametrize("status", ["ND", "NA", "NC"])
def test_the_filler_number_is_no_value(tmp_path: Path, status: str) -> None:
    rows = read(archive(tmp_path / "a.zip", groups={"MAIN": series(obs=OBS.replace('"A"', f'"{status}"').replace("1.50", "-9999"))}))
    assert rows[0][1][3:] == (None, status)


@pytest.mark.parametrize("text", [
    series(obs=OBS.replace('"A"', '"ND"')), series(obs=OBS.replace('"A"', '"Z"')), series(obs=OBS.replace("1.50", "NaN")), series(obs=OBS.replace("1.50", "1,5")),
    series(obs=OBS.replace("2026-12-01", "2026-13-01")), series(holder="NEW"), series(multiplier="many"), series().replace("Short", "Brief"), series().replace(' FREQ="9"', ""),
    series()[:-3],
])
def test_anything_unexpected_stops(tmp_path: Path, text: str) -> None:
    with pytest.raises(DamagedFileError):
        read(archive(tmp_path / "a.zip", groups={"MAIN": text}))


def test_an_unknown_release_stops(tmp_path: Path) -> None:
    with pytest.raises(DamagedFileError, match="not a release we know"):
        read(archive(tmp_path / "a.zip", release="H99"))


def test_the_catalog_names_every_release_once(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def entry(url: str, name: str | None = None) -> DirectoryEntry:
        asked.append(url)
        return DirectoryEntry(name or url.rsplit("/", 1)[-1], url, 1)

    monkeypatch.setattr(census_files, "remote_entry", entry)
    product = products()["federal_reserve"]
    connector = CensusFilesConnector(product, 2026)
    connector.files = select_files(product, 2026)
    specs = [connector._spec(file.url) for file in connector.files]
    names = [spec.filename.rsplit("/", 1)[-1] for spec in specs]
    assert {name.removeprefix("FRB_").removesuffix(".zip").removesuffix("_xml").upper() for name in names} == fr.RELEASES
    assert len({spec.artifact_key for spec in specs}) == len(set(names)) == len(fr.RELEASES) == len(asked)


@pytest.fixture
def small(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(fr, "RELEASES", frozenset({"H8", "Z1"}))
    yield


def publish(keep: Keep, folder: Path, release: str, groups: dict[str, str]) -> None:  # noqa: F811
    keep("federal_reserve", 2026, f"FRB_{release}_xml.zip", archive(folder / "made.zip", release, groups).read_bytes().decode("latin-1"))


def edition(keep: Keep, folder: Path) -> None:  # noqa: F811
    publish(keep, folder, "H8", {"MAIN": series(), "AGAIN": series()})
    publish(keep, folder, "Z1", {"MAIN": series("S1") + series("S2")})


@pytest.mark.db
def test_only_the_release_that_changed_is_replaced(keep: Keep, tmp_path: Path, small: None) -> None:  # noqa: F811
    edition(keep, tmp_path)
    made = load("federal_reserve", 2026)
    assert made["rows"] == {"federal_reserve_series": 3, "federal_reserve_group": 4, "federal_reserve_attribute": 6, "federal_reserve_value": 3}
    assert load("federal_reserve", 2026)["already_loaded"]
    before = query("SELECT DISTINCT release, file_no FROM fact.federal_reserve_value ORDER BY 1")
    publish(keep, tmp_path, "H8", {"MAIN": series(obs=OBS.replace("1.50", "1.75"))})
    assert load("federal_reserve", 2026)["files"] == 1
    after = query("SELECT DISTINCT release, file_no FROM fact.federal_reserve_value ORDER BY 1")
    assert after[1] == before[1] and after[0] != before[0], "the unchanged release keeps its rows"
    assert query("SELECT release, value, amount FROM fact.federal_reserve WHERE series_code = 'S1' ORDER BY 1") == [
        ("H8", Decimal("1.75"), Decimal(1750000000)), ("Z1", Decimal("1.50"), Decimal(1500000000))]
    assert query("SELECT count(*) FROM fact.statistics_file WHERE product = 'federal_reserve'") == [(2,)]


@pytest.mark.db
def test_a_series_without_values_leaves_the_loaded_edition(keep: Keep, tmp_path: Path, small: None) -> None:  # noqa: F811
    edition(keep, tmp_path)
    load("federal_reserve", 2026)
    publish(keep, tmp_path, "Z1", {"MAIN": series("S1") + series("S2", obs="")})
    with pytest.raises(fr.IncompleteReleaseError, match="0 series have no description and 1 have no values"):
        load("federal_reserve", 2026)
    assert query("SELECT count(*) FROM fact.federal_reserve_value") == [(3,)]
