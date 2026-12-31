"""Unit tests for scripts/search_catalogs.py (offline, no live HTTP)."""

from __future__ import annotations

import gzip
import http.client
import importlib.util
import io
import json
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "search_catalogs.py"
spec = importlib.util.spec_from_file_location("search_catalogs", SCRIPT)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

RECORDS = [
    {
        "title": "Medicaid Enrollment",
        "description": "<p>People enrolled by state code</p>",
        "publisher": {"name": "CMS"},
        "modified": "2026-03-01T00:00:00Z",
        "distribution": [{"mediaType": "text/csv", "downloadURL": "https://example.gov/a.csv"}],
    },
    {"title": "Hospital list", "description": "Mentions Medicaid enrollment.", "modified": "2020-01-01"},
    {"title": "Rail safety", "description": "Accidents by county", "modified": "2026-01-01"},
]


@pytest.fixture
def cache(tmp_path: Path) -> Path:
    (tmp_path / "cms.json").write_text(json.dumps({"dataset": RECORDS}), encoding="utf-8")
    return tmp_path


def entries(cache: Path) -> list[tuple[str, dict]]:
    return mod.load(["cms"], cache)[0]


def test_search_needs_every_word_and_puts_title_matches_first(cache: Path) -> None:
    titles = [entry["title"] for entry in mod.search(entries(cache), ["medicaid", "enroll"])]
    assert titles == ["Medicaid Enrollment", "Hospital list"]


def test_search_filters_on_key_and_date(cache: Path) -> None:
    found = entries(cache)
    assert [e["title"] for e in mod.search(found, ["a"], keys=["county"])] == ["Rail safety"]
    assert [e["title"] for e in mod.search(found, ["medicaid"], since="2026-01-01")] == ["Medicaid Enrollment"]


def test_search_lists_a_repeated_record_once(cache: Path) -> None:
    assert len(mod.search(entries(cache) * 2, ["rail"])) == 1


def test_normalize_reads_the_shapes_publishers_use() -> None:
    entry = mod.normalize(RECORDS[0], "cms")
    assert (entry["publisher"], entry["description"]) == ("CMS", "People enrolled by state code")
    assert (entry["formats"], entry["files"]) == (["csv"], ["https://example.gov/a.csv"])
    assert mod.normalize({"title": "ACS", "c_vintage": 2023}, "census")["title"] == "ACS (2023)"
    assert mod.normalize({"name": "Disasters", "distribution": None}, "fema")["title"] == "Disasters"


@pytest.mark.parametrize("payload", [{}, {"dataset": []}, "text", []])
def test_a_file_without_datasets_is_refused(payload: object) -> None:
    with pytest.raises(ValueError, match="no list"):
        mod.records(payload)


def test_a_list_that_is_not_saved_is_named(cache: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert mod.main(["--cache", str(cache), "search", "rail"]) == 0
    printed = capsys.readouterr()
    assert "Rail safety" in printed.out
    assert "Not searched" in printed.err and "census" in printed.err


def test_a_failed_download_keeps_the_saved_list(cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = (cache / "cms.json").read_bytes()
    for answer in (b"<html>blocked</html>", b'{"dataset": []}'):
        monkeypatch.setattr(mod.urllib.request, "urlopen", lambda *a, _body=answer, **k: io.BytesIO(_body))
        monkeypatch.setattr(mod.time, "sleep", lambda _seconds: None)
        assert "FAILED" in mod.fetch_one("cms", "https://example.gov", cache)
        assert (cache / "cms.json").read_bytes() == before


def test_a_compressed_answer_is_saved_readable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = gzip.compress(json.dumps({"dataset": RECORDS}).encode())
    monkeypatch.setattr(mod.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(body))
    assert mod.fetch_one("cms", "https://example.gov", tmp_path) == "cms: 3 datasets"
    assert len(entries(tmp_path)) == 3


def test_a_download_that_breaks_off_is_reported(cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Broken(io.BytesIO):
        def read(self, *_args: object) -> bytes:
            raise http.client.IncompleteRead(b"{")

    monkeypatch.setattr(mod.urllib.request, "urlopen", lambda *a, **k: Broken())
    monkeypatch.setattr(mod.time, "sleep", lambda _seconds: None)
    assert "FAILED" in mod.fetch_one("cms", "https://example.gov", cache)


def test_a_catalog_named_twice_is_asked_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = []
    monkeypatch.setattr(mod, "fetch_one", lambda name, *a: asked.append(name) or f"{name}: 1 datasets")
    assert mod.fetch(["cms", "cms"], tmp_path)
    assert asked == ["cms"]


def test_show_prints_every_publisher_field(cache: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert mod.main(["--cache", str(cache), "show", "cms", "medicaid enrollment"]) == 0
    assert json.loads(capsys.readouterr().out) == [RECORDS[0]]


def test_a_refusal_is_not_asked_again(cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def refuse(*_args: object, **_kwargs: object) -> None:
        calls.append(1)
        raise urllib.error.HTTPError("https://example.gov", 403, "no", Message(), None)

    monkeypatch.setattr(mod.urllib.request, "urlopen", refuse)
    assert "answered 403" in mod.fetch_one("cms", "https://example.gov", cache)
    assert len(calls) == 1


def test_a_fresh_list_is_not_asked_for_again(cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "fetch_one", lambda *a: pytest.fail("asked the publisher again"))
    assert mod.fetch(["cms"], cache)
