"""BLS's bulk files: the contact reaches BLS and nobody else, and a refusal or a cut-off download is never taken for data."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from opendiscourse_research.config import settings
from opendiscourse_research.providers import bls_files

CONTACT = "someone@example.org"
URL = bls_files.file_url("cu", "cu.item")


def answer(status: int = 200, body: bytes = b"data", **headers: str) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, content=body, headers=headers)

    return httpx.MockTransport(handle), seen


@pytest.fixture(autouse=True)
def contact(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "bls_contact", CONTACT)


@pytest.fixture
def no_wait() -> Callable[[float], None]:
    return lambda seconds: None


def test_the_contact_is_sent_and_the_file_is_kept(tmp_path: Path, no_wait: Callable[[float], None]) -> None:
    transport, seen = answer()
    assert bls_files.download(URL, tmp_path / "cu.item", transport=transport, sleep=no_wait) == 4
    assert (tmp_path / "cu.item").read_bytes() == b"data" and [p.name for p in tmp_path.iterdir()] == ["cu.item"]
    assert CONTACT in seen[0].headers["user-agent"] and CONTACT not in str(seen[0].url)
    assert bls_files.read_folder(transport=transport, sleep=no_wait) == "data"


@pytest.mark.parametrize("value", [None, "", "  ", "a\nb", "é@example.org"])
def test_nothing_is_asked_without_a_usable_contact(monkeypatch: pytest.MonkeyPatch, no_wait: Callable[[float], None], value: str | None) -> None:
    monkeypatch.setattr(settings, "bls_contact", value)
    transport, seen = answer()
    with pytest.raises(bls_files.BlsAccessError, match="BLS_CONTACT"):
        bls_files.read_folder(transport=transport, sleep=no_wait)
    assert not seen


@pytest.mark.parametrize("url", ["http://download.bls.gov/x", "https://example.org/x", "https://download.bls.gov.example.org/x", "https://download.bls.gov@example.org/x"])
def test_no_other_host_gets_the_contact(no_wait: Callable[[float], None], url: str) -> None:
    transport, seen = answer()
    with pytest.raises(bls_files.BlsAccessError, match="not a file of"):
        bls_files.read_folder(url, transport=transport, sleep=no_wait)
    assert not seen


@pytest.mark.parametrize(("status", "headers"), [(302, {"location": "https://example.org/"}), (403, {}), (500, {})])
def test_a_refusal_or_a_redirect_stops(tmp_path: Path, no_wait: Callable[[float], None], status: int, headers: dict[str, str]) -> None:
    transport, seen = answer(status, b"<html>Access denied", **headers)
    with pytest.raises(bls_files.BlsAccessError, match=str(status)) as error:
        bls_files.download(URL, tmp_path / "cu.item", transport=transport, sleep=no_wait)
    assert len(seen) == 1 and not list(tmp_path.iterdir()) and CONTACT not in str(error.value)


def test_a_short_file_does_not_take_the_name(tmp_path: Path, no_wait: Callable[[float], None]) -> None:
    transport, _ = answer(200, b"data", **{"content-length": "9"})
    with pytest.raises(bls_files.BlsAccessError, match="announced 9 bytes"):
        bls_files.download(URL, tmp_path / "cu.item", transport=transport, sleep=no_wait)
    assert not (tmp_path / "cu.item").exists()
