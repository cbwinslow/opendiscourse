"""Whole-country downloads: folder reading, refusal of partial sets, and a rerun-safe connector."""

from __future__ import annotations

import io
import os
import re
import shutil
import tarfile
from dataclasses import replace
from pathlib import Path

import pytest

from opendiscourse_research.ingestion import census_files as cf
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers.census import DirectoryEntry, directory_entries

BASE = "https://www2.census.gov/x/"


def _entries(*names: str, size: int = 10) -> list[DirectoryEntry]:
    return [DirectoryEntry(n, BASE + n, size) for n in names]


def test_directory_page_gives_files_with_sizes_and_skips_folders_and_site_links() -> None:
    html = (
        '<a href="https://www.census.gov/about">About</a><table>'
        '<tr><td><a href="?C=N;O=D">Name</a></td></tr>'
        '<tr><td><a href="1_year/">1_year/</a></td><td align="right">2019-01-01 10:00  </td><td align="right">  - </td></tr>'
        '<tr><td><a href="All.zip">All.zip</a></td><td align="right">2019-01-01 10:00  </td><td align="right">6.5G</td></tr>'
        '<tr><td><a href="n.txt">n.txt</a></td><td align="right">2019-01-01 10:00  </td><td align="right">426 </td></tr></table>'
    )
    assert directory_entries(BASE, html) == [
        DirectoryEntry("All.zip", BASE + "All.zip", int(6.5 * (1 << 30))), DirectoryEntry("n.txt", BASE + "n.txt", 426),
    ]


def test_a_missing_part_of_the_country_is_refused() -> None:
    rule = {"expect": [r"Tracts.*"], "state_pattern": None}
    with pytest.raises(cf.IncompleteCoverageError, match="no file matches"):
        cf.require_whole_country(["All.zip"], rule, "acs 2019")
    rule = {"expect": [], "state_pattern": r"est-([a-z]{2})\."}
    names = [f"est-{s}.txt" for s in cf.STATE_POSTAL]
    cf.require_whole_country(names, rule, "saipe")
    with pytest.raises(cf.IncompleteCoverageError, match="1 states missing: wy"):
        cf.require_whole_country([n for n in names if n != "est-wy.txt"], rule, "saipe")


def test_fips_states_are_fifty_plus_dc() -> None:
    assert len(cf.STATE_FIPS) == len(cf.STATE_POSTAL) == 51


def test_every_product_rule_applies_to_each_of_its_years() -> None:
    for product in cf.products().values():
        for year in product.years:
            folders = product.folders_for(year)
            assert folders, (product.name, year)
            assert not any("{" in f["path"] for f in folders)
            assert any(f["expect"] or f["state_pattern"] or f["files"] for f in folders)
            assert not any("{year}" in p or "{yy}" in p for f in folders for p in [*f["include"], *f["expect"], f["state_pattern"] or ""])


def test_every_address_names_one_server() -> None:
    """The base of a product and the path of a file make one address: not two servers in a row, and not none."""
    server = re.compile(r"[a-z0-9.]+\.gov")
    for product in cf.products().values():
        for folder in product.folders:
            paths = [folder["path"]] if folder.get("path") else []
            paths += [file if isinstance(file, str) else file["path"] for file in folder.get("files", [])]
            for path in [*paths, *folder.get("bundles", [])]:
                address = product.host + path
                assert len(server.findall(address)) == 1 and server.fullmatch(address.split("/")[2]), f"{product.name}: {address}"


def test_years_the_publisher_left_out_are_not_requested() -> None:
    poverty = cf.products()["poverty_and_income"]
    assert [len(poverty.folders_for(y)) for y in (1993, 1995, 1996, 1997, 1998, 2025)] == [1, 2, 1, 2, 1, 2]
    assert 1994 not in poverty.years
    assert 2004 not in cf.products()["government_finances"].years


def test_older_and_newer_releases_use_their_own_folders() -> None:
    acs = cf.products()["acs5_areas"]
    assert any("5_year_entire_sf" in f["path"] for f in acs.folders_for(2020))
    assert all("table-based-SF" in f["path"] for f in acs.folders_for(2021))


def test_connector_keeps_every_file_and_records_the_total(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    product = cf.Product("p", "census.acs_5_bulk", "t", (2019,), ({"path": "a/", "include": [".*"], "expect": ["b.txt"]},))
    fetched, asked = [], []

    def fetch(spec, **options):
        fetched.append(spec.filename)
        asked.append(options.get("overwrite", False))
        path = tmp_path / spec.filename.replace("/", "_")
        path.write_bytes(b"12345")
        return path

    class Run:
        record_count = 0

    monkeypatch.setattr(cf.CensusFilesConnector, "start_run", lambda self: Run())
    monkeypatch.setattr(cf, "storage_preview", lambda *a, **k: {"approved": True})
    connector = cf.CensusFilesConnector(product, 2019, listing=lambda url: _entries("a.txt", "b.txt"), fetch=fetch)
    run_connector(connector)
    assert fetched == ["p/2019/a.txt", "p/2019/b.txt"]
    assert connector.result == {"product": "p", "year": 2019, "files": 2, "bytes": 10}
    run_connector(cf.CensusFilesConnector(product, 2019, listing=lambda url: _entries("a.txt", "b.txt"), fetch=fetch, refresh=True))
    assert asked == [False, False, True, True], "a refresh asks the publisher again although the files are held"

    pauses: list[float] = []
    slow = replace(product, pause=5)
    run_connector(cf.CensusFilesConnector(slow, 2019, listing=lambda url: _entries("a.txt", "b.txt", "c.txt"), fetch=fetch, sleep=pauses.append))
    assert pauses == [5, 5], "one pause between two files, none after the last"
    os.utime(tmp_path / "p_2019_a.txt", (1, 1))
    run_connector(cf.CensusFilesConnector(slow, 2019, listing=lambda url: _entries("a.txt", "b.txt"), fetch=lambda *a, **k: tmp_path / "p_2019_a.txt", sleep=pauses.append))
    assert pauses == [5, 5], "a file that was kept earlier asks nothing of the publisher"


def test_a_full_disk_stops_before_any_transfer(monkeypatch: pytest.MonkeyPatch) -> None:
    product = cf.Product("p", "census.acs_5_bulk", "t", (2019,), ({"path": "a/", "include": [".*"], "expect": []},))
    monkeypatch.setattr(cf, "storage_preview", lambda *a, **k: {"approved": False, "reason": "too small", "path": "/x"})
    connector = cf.CensusFilesConnector(product, 2019, listing=lambda url: _entries("a.txt"), fetch=lambda *a, **k: pytest.fail("fetched"))
    with pytest.raises(RuntimeError, match="too small"):
        run_connector(connector)


def test_run_mode_is_one_the_run_ledger_accepts() -> None:
    assert cf.CensusFilesConnector.run_mode in {"backfill", "incremental", "manual", "plan"}


def test_one_folder_per_state_is_read_in_full_and_a_missing_state_is_refused() -> None:
    product = cf.products()["acs1_areas"]
    states = sorted({*cf.STATE_POSTAL, "us", "pr"})

    def listing(url: str) -> list[DirectoryEntry]:
        code = url.rstrip("/").rsplit("/", 1)[-1]
        names = ["merge_5_6_final.xls", "readme2007.pdf"] if len(code) > 2 else [f"all_{code}.zip", f"g20071{code}.txt", f"20071{code}0001000.zip"]
        return [DirectoryEntry(n, url + n, 1) for n in names]

    files = cf.select_files(product, 2007, listing, lambda url: [f"{url}{s}/" for s in states])
    assert len(files) == 2 * len(states) + 1  # and the list of tables
    with pytest.raises(cf.IncompleteCoverageError, match="states missing: tx"):
        cf.select_files(product, 2007, listing, lambda url: [f"{url}{s}/" for s in states if s != "tx"])


def test_a_busy_server_is_given_the_time_it_asks_for(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from opendiscourse_research.providers import census

    answers = [httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(503), httpx.Response(200, text="ok")]

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def request(self, method: str, url: str) -> httpx.Response:
            answer = answers.pop(0)
            answer.request = httpx.Request(method, url)
            return answer

    waits: list[float] = []
    monkeypatch.setattr(census, "client", Client)
    assert census._polite("GET", BASE, sleep=waits.append).text == "ok"
    assert [w for w in waits if w != census.PAUSE_SECONDS] == [7.0, 10.0]


def test_a_firewall_page_is_retried_and_then_named_as_the_cause(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from opendiscourse_research.providers import census

    pages = ["<title>Request Rejected</title>", "ok"]

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def request(self, method: str, url: str) -> httpx.Response:
            return httpx.Response(200, text=pages.pop(0) if len(pages) > 1 else pages[0], request=httpx.Request(method, url))

    monkeypatch.setattr(census, "client", Client)
    assert census._polite("GET", BASE, sleep=lambda _: None).text == "ok"
    pages[:] = ["Request Rejected"]
    with pytest.raises(ValueError, match="firewall rejected"):
        census._polite("GET", BASE, tries=2, sleep=lambda _: None)


def test_housing_survey_samples_follow_the_years_the_publisher_released() -> None:
    survey = cf.products()["american_housing_survey"]
    samples = {y: [f["expect"][0].split()[2] for f in survey.folders_for(y)] for y in (1973, 1982, 1995, 1999)}
    assert samples == {1973: ["National"], 1982: ["Metropolitan"], 1995: ["National", "Metropolitan"], 1999: ["National"]}


def test_a_description_without_a_stated_size_is_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from opendiscourse_research.providers import census

    def answer(method: str, url: str) -> httpx.Response:
        return httpx.Response(200, content=b'{"a": 1}' if method == "GET" else b"", headers={} if method == "GET" else {"transfer-encoding": "chunked"})

    monkeypatch.setattr(census, "_polite", answer)
    assert census.remote_entry("https://api.census.gov/data/x/groups.json").bytes == 8
    assert census.remote_entry("https://www2.census.gov/x.zip").bytes is None  # a large file without a size still stops at the capacity gate


def test_two_files_of_the_same_name_are_kept_under_the_names_in_the_catalog() -> None:
    connector = cf.CensusFilesConnector(cf.products()["population_groups"], 2020)
    [folder] = connector.product.folders_for(2020)
    connector.files = [cf.DirectoryEntry(file["name"], "https://" + file["path"], 1) for file in folder["files"] if isinstance(file, dict)]
    specs = [connector._spec(entry.url) for entry in connector.files]
    assert [spec.filename for spec in specs] == [f"population_groups/2020/ddhc{letter}-variables.json" for letter in "ab"]
    assert specs[0].artifact_key == "population_groups:2020:/data/2020/dec/ddhca/ddhca-variables.json"


def test_a_refused_file_comes_from_the_bundle_or_is_named_at_the_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The site answers for one file with a page of its own; the others are still fetched."""
    product = cf.Product("p", "census.decennial", "t", (2000,), ({"path": "a/", "include": [r".*[.]txt"], "expect": [], "bundles": ["a/all.tgz"]},), host="https://x/")
    with tarfile.open(tmp_path / "all.tgz", "w:gz") as bundle:
        member = tarfile.TarInfo("inner/b.txt")
        member.size = 4
        bundle.addfile(member, io.BytesIO(b"real"))
    asked: list[str] = []
    refuse = {"b.txt"}

    def fetch(spec, **options):
        name = spec.filename.rsplit("/", 1)[-1]
        asked.append(name)
        if name in refuse:
            raise ValueError(f"{spec.url} returned HTML content-type for a non-HTML artifact")
        path = tmp_path / name
        if name != "all.tgz":
            path.write_bytes(b"12345")
        return path

    kept: list[tuple[str, str, bytes]] = []

    def register(spec, path):
        kept.append((spec.artifact_key, spec.metadata["taken_from"], path.read_bytes()))
        shutil.copy(path, tmp_path / "kept.txt")
        return tmp_path / "kept.txt"

    class Run:
        record_count = 0

    monkeypatch.setattr(cf.CensusFilesConnector, "start_run", lambda self: Run())
    monkeypatch.setattr(cf, "storage_preview", lambda *a, **k: {"approved": True})
    monkeypatch.setattr(cf, "register_local", register)

    def load(*names: str) -> cf.CensusFilesConnector:
        asked.clear()
        listing = [DirectoryEntry(n, f"https://x/a/{n}", 1) for n in names]
        connector = cf.CensusFilesConnector(product, 2000, listing=lambda url: listing, fetch=fetch)
        run_connector(connector)
        return connector

    assert load("a.txt", "b.txt", "c.txt").result["taken_from_a_bundle"] == ["b.txt"]
    assert asked == ["a.txt", "b.txt", "all.tgz", "c.txt"]
    assert kept == [("p:2000:/a/b.txt", "https://x/a/all.tgz", b"real")]
    refuse.add("c.txt")  # not in the bundle
    with pytest.raises(cf.IncompleteCoverageError, match="refused 1 files.*c.txt"):
        load("a.txt", "b.txt", "c.txt", "d.txt")
    assert asked[-1] == "d.txt", "the files after a refused one are still fetched"
    many = [f"r{n}.txt" for n in range(9)]
    refuse.update(many)
    with pytest.raises(ValueError, match="returned HTML"):
        load(*many)
    assert asked.count("all.tgz") == cf.REFUSED_IN_A_ROW - 1 and "r5.txt" not in asked, "a site that refuses everything is left alone"
