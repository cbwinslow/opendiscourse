"""Congress.gov retries: a short outage is waited out, a page that never works is given up soon."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from opendiscourse_research.providers import congress_api
from opendiscourse_research.providers.congress_api import (
    CongressServerError,
    congress_get,
)
from opendiscourse_research.providers.congress_bills import CongressBillClient
from opendiscourse_research.rate_gate import SharedRateGate

Answer = int | Exception
URL = "https://api.congress.gov/v3/nomination/114/1076/actions"


@pytest.fixture
def pauses(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the pauses between tries instead of sleeping."""
    waited: list[float] = []
    monkeypatch.setattr(congress_api.time, "sleep", waited.append)
    return waited


def _gate(tmp_path: Path) -> SharedRateGate:
    now = [1_000.0]
    return SharedRateGate(tmp_path / "gate.json", fallback_limit=1_000_000, window_seconds=3600, clock=lambda: now[0],
                          sleep=lambda seconds: now.__setitem__(0, now[0] + seconds))


def _http(answers: list[Answer], asked: list[str]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        answer = answers[min(len(asked), len(answers) - 1)]
        asked.append(str(request.url))
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer, content=b"{}")

    return httpx.Client(transport=httpx.MockTransport(handler))


def _by_client(http: httpx.Client, gate: SharedRateGate) -> object:
    return CongressBillClient(http=http, api_key="k", gate=gate).pages("/nomination/114/1076/actions")


def _by_function(http: httpx.Client, gate: SharedRateGate) -> object:
    return congress_get(http, URL, gate=gate)


both = pytest.mark.parametrize("ask", [_by_client, _by_function])
Ask = Callable[[httpx.Client, SharedRateGate], object]


@both
def test_a_short_outage_is_waited_out(ask: Ask, tmp_path: Path, pauses: list[float]) -> None:
    asked: list[str] = []
    ask(_http([httpx.ReadTimeout("slow")] * 7 + [200], asked), _gate(tmp_path))
    assert len(asked) == 8
    assert pauses == [1, 2, 4, 8, 16, 32, 60]


@both
def test_a_lost_connection_ends_the_run_after_minutes(ask: Ask, tmp_path: Path, pauses: list[float]) -> None:
    asked: list[str] = []
    with pytest.raises(RuntimeError, match="did not answer .*ConnectError"):
        ask(_http([httpx.ConnectError("down")], asked), _gate(tmp_path))
    assert len(asked) == 10
    assert sum(pauses) == 243


def test_a_page_that_never_works_is_given_up_soon(tmp_path: Path, pauses: list[float]) -> None:
    asked: list[str] = []
    with pytest.raises(CongressServerError, match="HTTP 500"):
        _by_client(_http([500], asked), _gate(tmp_path))
    assert len(asked) == 5
    assert pauses == [1, 2, 4, 8]


@both
def test_the_turnstile_alone_waits_out_a_429(ask: Ask, tmp_path: Path, pauses: list[float]) -> None:
    asked: list[str] = []
    ask(_http([429, 200], asked), _gate(tmp_path))
    assert len(asked) == 2
    assert not any(pauses)
