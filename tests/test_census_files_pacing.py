"""Unit test verifying Census directory listings honor product.pause."""

from __future__ import annotations

from opendiscourse_research.ingestion.census_files import DirectoryEntry, _entries_in


def test_entries_in_pauses_between_subfolders() -> None:
    pauses: list[float] = []
    folder = {"path": "data/", "each_subfolder": True, "files": []}
    places = ["https://example.test/data/AL/", "https://example.test/data/AK/", "https://example.test/data/AZ/"]

    def fake_folders(_url: str) -> list[str]:
        return places

    def fake_listing(url: str) -> list[DirectoryEntry]:
        return [DirectoryEntry(url=f"{url}file.zip", name="file.zip", bytes=10)]

    entries = _entries_in(
        folder,
        "https://example.test/",
        fake_listing,
        fake_folders,
        pause=20,
        sleep=pauses.append,
    )
    assert len(entries) == 3
    assert pauses == [20, 20]


def test_named_files_are_asked_for_at_the_same_pace(monkeypatch) -> None:
    """Fifty named files are fifty requests, just like fifty folder pages."""
    pauses: list[float] = []
    monkeypatch.setattr("opendiscourse_research.ingestion.census_files.remote_entry", lambda url, name=None: DirectoryEntry(name or url.rsplit("/", 1)[-1], url, 1))
    folder = {"files": ["a/al.zip", "b/ak.zip", {"path": "api?get=1", "name": "list.json"}]}
    entries = _entries_in(folder, "https://example.test/", lambda _: [], lambda _: [], pause=20, sleep=pauses.append)
    assert [e.name for e in entries] == ["al.zip", "ak.zip", "list.json"]
    assert pauses == [20, 20]
