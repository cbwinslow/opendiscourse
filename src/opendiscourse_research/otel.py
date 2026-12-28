"""Optional OpenTelemetry (OTel) bridge under ``spans.py`` (ADR 0013 Stage 3).

PostgreSQL (``ingest.span``) stays the primary store so anyone can run
OpenDiscourse with zero extra services. When the optional ``otel`` extra is
installed and ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set (or a custom tracer
provider is registered), every ``spans.span``, ``spans.traced``, and
``spans.record`` call is mirrored to OpenTelemetry automatically.

Secrets, query strings, and bound SQL values are never sent: callers pass
already-redacted names and fields. Telemetry failures never break a load.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from typing import Any

from .telemetry import redact, redact_fields

_SERVICE_NAME_DEFAULT = "opendiscourse-research"
_TRACER_NAME = "opendiscourse_research.spans"

_initialized = False
_tracer: Any = None
_provider: Any = None


def otel_available() -> bool:
    """Return True when ``opentelemetry-api`` is installed."""
    try:
        import opentelemetry.trace  # noqa: F401
    except ImportError:
        return False
    return True


def is_configured() -> bool:
    """Return True when an OTLP endpoint is configured or a provider was attached."""
    if _provider is not None:
        return True
    return bool(
        os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
        or os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
    )


def reset() -> None:
    """Reset cached tracer state (primarily for tests)."""
    global _initialized, _tracer, _provider
    _initialized = False
    _tracer = None
    _provider = None


def set_tracer_provider(provider: Any) -> None:
    """Attach an explicit OpenTelemetry TracerProvider (for tests or hosts)."""
    global _initialized, _tracer, _provider
    _provider = provider
    _tracer = provider.get_tracer(_TRACER_NAME) if provider is not None else None
    _initialized = True


def _get_tracer() -> Any:
    """Lazily configure the OpenTelemetry tracer when available and requested."""
    global _initialized, _tracer, _provider
    if _initialized:
        return _tracer
    _initialized = True
    if not otel_available() or not is_configured():
        return None
    with suppress(Exception):
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        service_name = os.environ.get("OTEL_SERVICE_NAME") or _SERVICE_NAME_DEFAULT
        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)
        _provider = provider
        _tracer = provider.get_tracer(_TRACER_NAME)
    return _tracer


def _clean_attrs(kind: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Convert redacted fields into OTel-safe scalar attributes."""
    attrs: dict[str, Any] = {"od.kind": kind}
    for key, value in redact_fields(fields).items():
        if value is None:
            continue
        if isinstance(value, (bool, int, float, str)):
            attrs[f"od.{key}"] = value[:500] if isinstance(value, str) else value
        else:
            attrs[f"od.{key}"] = redact(str(value))[:500]
    return attrs


@contextmanager
def start_span(kind: str, name: str, **fields: Any) -> Iterator[Any]:
    """Mirror an active ``spans.span`` context to OpenTelemetry when enabled."""
    tracer = _get_tracer()
    if tracer is None:
        yield None
        return
    clean_name = redact(name)[:300]
    attrs = _clean_attrs(kind, fields)
    cm = None
    otel_span = None
    with suppress(Exception):
        cm = tracer.start_as_current_span(clean_name, attributes=attrs)
        otel_span = cm.__enter__()
    if cm is None or otel_span is None:
        yield None
        return
    try:
        yield otel_span
    except BaseException as exc:
        with suppress(Exception):
            from opentelemetry.trace import Status, StatusCode

            otel_span.set_status(
                Status(StatusCode.ERROR, redact(f"{type(exc).__name__}: {exc}")[:300])
            )
            otel_span.record_exception(exc)
        cm.__exit__(type(exc), exc, exc.__traceback__)
        raise
    else:
        cm.__exit__(None, None, None)


def record_span(
    kind: str,
    name: str,
    seconds: float,
    *,
    status: str = "ok",
    started_at: datetime | None = None,
    **fields: Any,
) -> None:
    """Emit a completed measurement (e.g., timed HTTP call or COPY) to OTel."""
    tracer = _get_tracer()
    if tracer is None:
        return
    with suppress(Exception):
        attrs = _clean_attrs(kind, fields)
        start_ns = int(started_at.timestamp() * 1_000_000_000) if started_at else None
        end_ns = (
            start_ns + int(max(seconds, 0.0) * 1_000_000_000)
            if start_ns is not None
            else None
        )
        kwargs: dict[str, Any] = {"attributes": attrs}
        if start_ns is not None:
            kwargs["start_time"] = start_ns
        otel_span = tracer.start_span(redact(name)[:300], **kwargs)
        if status == "error":
            with suppress(Exception):
                from opentelemetry.trace import Status, StatusCode

                otel_span.set_status(Status(StatusCode.ERROR, "error"))
        otel_span.end(end_time=end_ns)


def force_flush(timeout_millis: int = 5000) -> bool:
    """Best-effort flush of any buffered OTel spans at command exit."""
    if _provider is None:
        return False
    with suppress(Exception):
        return bool(_provider.force_flush(timeout_millis))
    return False
