"""Guard test: every provider creating ``httpx.Client`` must call ``telemetry.instrument``."""

from __future__ import annotations

from pathlib import Path

PROVIDERS_DIR = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "opendiscourse_research"
    / "providers"
)


def test_all_http_providers_use_telemetry_instrument() -> None:
    missing: list[str] = []
    for path in sorted(PROVIDERS_DIR.glob("*.py")):
        if path.name == "__init__.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "httpx.Client(" in text and "instrument(" not in text:
            missing.append(path.name)
    assert not missing, (
        "Providers creating httpx.Client(...) must wrap it with "
        f"telemetry.instrument(): {', '.join(missing)}"
    )
