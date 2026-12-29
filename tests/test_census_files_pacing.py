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
