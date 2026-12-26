"""Unit tests for the govtrack/misconduct parser and Connector."""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

import pytest

from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.misconduct import (
    GovTrackMisconductConnector,
    parse_misconduct_yaml,
)

SAMPLE_YAML = b"""
- person: 456969
  name: Justice
  allegation: failure to file a timely annual financial disclosure report
  text: Sen. Justice was admonished by the Senate Select Committee on Ethics.
  consequences:
  - date: 2026-11-10
    body: Senate Select Committee on Ethics
    action: public letter of admonishment
    link: https://www.ethics.senate.gov/example.pdf
    tags: ethics
  tags: resolved ethics
- person: 412739
  name: Gomez
  allegation: partial date and year-only consequences
  text: Historical example with partial dates.
  consequences:
  - date: "2024-08"
    body: Committee on Ethics
    action: began an investigation
    text: Additional detail text.
  - date: 1978
    body: House
    action: reprimand
  tags: unresolved crime
"""


def test_parse_misconduct_yaml_preserves_all_fields_and_partial_dates() -> None:
    cases, consequences = parse_misconduct_yaml(SAMPLE_YAML)
    assert len(cases) == 2
    assert len(consequences) == 3

    first = cases[0]
    assert first["govtrack_id"] == 456969
    assert first["published_name"] == "Justice"
    assert first["is_resolved"] is True
    assert first["tags"] == ["resolved", "ethics"]
    assert first["tags_text"] == "resolved ethics"
    assert first["first_action_year"] == 2026
    assert first["last_action_year"] == 2026
    assert first["consequence_count"] == 1
    assert first["raw_record"]["person"] == 456969

    second = cases[1]
    assert second["is_resolved"] is False
    assert second["first_action_year"] == 1978
    assert second["last_action_year"] == 2024
    assert second["consequence_count"] == 2

    c1, c2, c3 = consequences
    assert c1["action_date"] == datetime.date(2026, 11, 10)
    assert c1["action_year"] == 2026
    assert c1["action_date_text"] == "2026-11-10"
    assert c1["tags"] == ["ethics"]

    assert c2["action_date"] is None
    assert c2["action_year"] == 2024
    assert c2["action_date_text"] == "2024-08"
    assert c2["detail_text"] == "Additional detail text."

    assert c3["action_date"] is None
    assert c3["action_year"] == 1978
    assert c3["action_date_text"] == "1978"


def test_parse_misconduct_yaml_keys_are_deterministic_on_prepend() -> None:
    cases_before, _ = parse_misconduct_yaml(SAMPLE_YAML)
    prepended = (
        b"- person: 999999\n  name: NewCase\n  allegation: new case\n  tags: unresolved\n  consequences: []\n"
        + SAMPLE_YAML
    )
    cases_after, _ = parse_misconduct_yaml(prepended)
    assert cases_after[1]["misconduct_key"] == cases_before[0]["misconduct_key"]
    assert cases_after[2]["misconduct_key"] == cases_before[1]["misconduct_key"]


def test_parse_misconduct_yaml_fails_fast_on_missing_person() -> None:
    bad = b"- name: Nobody\n  allegation: missing person id\n"
    with pytest.raises(ValueError, match="missing integer 'person'"):
        parse_misconduct_yaml(bad)


def test_parse_misconduct_yaml_fails_fast_on_bad_date() -> None:
    bad = b"- person: 123\n  name: Test\n  allegation: bad date\n  consequences:\n  - date: someday\n"
    with pytest.raises(ValueError, match="unrecognized misconduct consequence date"):
        parse_misconduct_yaml(bad)


class _FakeClient:
    url = "https://example.test/misconduct.yaml"

    def __init__(self, body: bytes) -> None:
        self._body = body

    def size(self) -> int:
        return len(self._body)

    def download(self) -> tuple[str, bytes]:
        return self.url, self._body


class _FakeConn:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def commit(self) -> None:
        return None


def test_connector_runs_end_to_end_and_links_only_by_govtrack_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Build 105 valid entries so the >=100 completeness guard passes.
    entries = []
    for i in range(105):
        entries.append(
            f"- person: {400000 + i}\n"
            f"  name: Member{i}\n"
            f"  allegation: allegation {i}\n"
            f"  tags: resolved ethics\n"
            f"  consequences:\n"
            f"  - date: 2025-01-15\n"
            f"    body: House Committee on Ethics\n"
            f"    action: admonition\n"
        )
    body = "".join(entries).encode("utf-8")

    artifact_id = uuid4()
    matched_person_id = uuid4()
    captured: dict[str, Any] = {}

    import opendiscourse_research.ingestion.misconduct as mod

    monkeypatch.setattr(mod, "current_artifacts", lambda _src: {})
    monkeypatch.setattr(
        mod,
        "storage_preview",
        lambda *_a, **_kw: {"approved": True, "reason": "ok", "path": str(tmp_path)},
    )
    monkeypatch.setattr(mod, "register_artifact", lambda *_a, **_kw: {"artifact_id": artifact_id})
    monkeypatch.setattr(mod, "connect", lambda: _FakeConn())
    monkeypatch.setattr(mod.repo, "govtrack_person_map", lambda _conn: {400000: matched_person_id})

    def _fake_replace(
        _conn: Any,
        cases: list[dict[str, Any]],
        consequences: list[dict[str, Any]],
        *,
        artifact_id: Any,
        run_id: Any,
    ) -> dict[str, int]:
        captured["cases"] = list(cases)
        captured["consequences"] = list(consequences)
        captured["artifact_id"] = artifact_id
        captured["run_id"] = run_id
        linked = sum(1 for c in cases if c["link_status"] == "linked")
        return {"cases": len(cases), "consequences": len(consequences), "linked": linked, "unmatched": len(cases) - linked}

    monkeypatch.setattr(mod.repo, "replace_misconduct", _fake_replace)

    class _FakeRun:
        run_id = uuid4()
        record_count = 0

        def record_target(self, *_a: Any, **_kw: Any) -> None:
            return None

    connector = GovTrackMisconductConnector(
        client=_FakeClient(body),  # type: ignore[arg-type]
        retain_dir=tmp_path / "raw",
    )
    monkeypatch.setattr(connector, "start_run", lambda: _FakeRun())
    monkeypatch.setattr(connector, "checkpoint", lambda ctx: ctx)

    run_connector(connector)

    assert connector.result["cases"] == 105
    assert connector.result["consequences"] == 105
    assert connector.result["linked"] == 1
    assert connector.result["unmatched"] == 104
    assert captured["cases"][0]["person_id"] == matched_person_id
    assert captured["cases"][0]["link_status"] == "linked"
    assert captured["cases"][1]["person_id"] is None
    assert captured["cases"][1]["link_status"] == "unmatched_govtrack_id"
    assert list((tmp_path / "raw").glob("*.yaml"))
