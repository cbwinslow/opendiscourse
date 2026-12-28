"""Offline tests for the optional OpenTelemetry bridge (ADR 0013 Stage 3)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime

import pytest

from opendiscourse_research import otel, spans


class _FakeSpan:
    def __init__(self, name: str, attributes: dict | None = None, start_time: int | None = None) -> None:
        self.name = name
        self.attributes = dict(attributes or {})
        self.start_time = start_time
        self.end_time: int | None = None
        self.ended = False

    def set_status(self, *_args, **_kwargs) -> None:
        pass

    def record_exception(self, *_args, **_kwargs) -> None:
        pass

    def end(self, end_time: int | None = None) -> None:
        self.ended = True
        self.end_time = end_time


class _FakeTracer:
    def __init__(self) -> None:
        self.started: list[_FakeSpan] = []

    @contextmanager
    def start_as_current_span(self, name: str, attributes: dict | None = None):
        s = _FakeSpan(name, attributes)
        self.started.append(s)
        try:
            yield s
        finally:
            s.end()

    def start_span(self, name: str, attributes: dict | None = None, start_time: int | None = None):
        s = _FakeSpan(name, attributes, start_time)
        self.started.append(s)
        return s


class _FakeProvider:
    def __init__(self) -> None:
        self.tracer = _FakeTracer()
        self.flushed = 0

    def get_tracer(self, _name: str) -> _FakeTracer:
        return self.tracer

    def force_flush(self, _timeout_millis: int = 5000) -> bool:
        self.flushed += 1
        return True


@pytest.fixture(autouse=True)
def _reset_telemetry():
    spans.reset()
    otel.reset()
    yield
    spans.reset()
    otel.reset()


def test_spans_work_without_otel_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    with spans.span("step", "local-only"):
        spans.record("http", "GET api.example.gov", 0.25, http_status=200)
    got = spans.collected()
    assert len(got) == 2


def test_otel_mirrors_spans_and_redacts_secrets() -> None:
    provider = _FakeProvider()
    otel.set_tracer_provider(provider)
    with spans.span("step", "fetch-data", api_key="SUPERSECRET999", rows=42):
        spans.record(
            "http",
            "GET api.example.gov",
            0.5,
            status="ok",
            started_at=datetime(2026, 12, 28, 12, 0, tzinfo=UTC),
            http_status=200,
        )
    assert len(provider.tracer.started) == 2
    outer, inner = provider.tracer.started
    assert outer.name == "fetch-data"
    assert outer.attributes["od.kind"] == "step"
    assert outer.attributes["od.rows"] == 42
    assert "SUPERSECRET999" not in str(outer.attributes)
    assert inner.name == "GET api.example.gov"
    assert inner.ended is True
    assert inner.end_time is not None and inner.start_time is not None
    assert inner.end_time - inner.start_time == 500_000_000
    assert otel.force_flush() is True
    assert provider.flushed == 1
