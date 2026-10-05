"""Offline coverage for the bounded FEC bulk Connector pilot."""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

from opendiscourse_research.capacity import RemoteObject
from opendiscourse_research.ingestion.connector import (
    Connector,
    ConnectorContext,
    run_connector,
)
from opendiscourse_research.ingestion.fec_bulk import (
    FIELDS,
    FECBulkConnector,
    discover_family,
    parse_row,
)
from opendiscourse_research.providers.fec import (
    FEC_BULK_BASE,
    FECBulkFile,
    official_pilot_files,
)


def _files(size: int | None = 10) -> tuple[FECBulkFile, ...]:
    return official_pilot_files(lambda url: RemoteObject(url, size, "fixture"))


def test_official_catalog_is_the_exact_four_file_2023_2024_pilot() -> None:
    files = _files()
    assert [item.filename for item in files] == [
        "cn24.zip",
        "cm24.zip",
        "ccl24.zip",
        "pas224.zip",
    ]
    assert all(item.url == f"{FEC_BULK_BASE}/2024/{item.filename}" for item in files)
    assert [item.artifact_key for item in files] == [
        "fec-pilot-2024-candidate",
        "fec-pilot-2024-committee",
        "fec-pilot-2024-linkage",
        "fec-pilot-2024-pas2",
    ]


def test_missing_publisher_size_fails_before_capacity_or_transfer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connector = FECBulkConnector(
        _files(None), downloader=lambda _spec: pytest.fail("downloaded")
    )
    monkeypatch.setattr(
        "opendiscourse_research.ingestion.fec_bulk.storage_preview",
        lambda *_a, **_k: pytest.fail("planned"),
    )
    with pytest.raises(ValueError, match="size is missing"):
        connector.discover(ConnectorContext(source_id=connector.source_id))


def test_preview_creates_itemized_capacity_manifest_without_transfer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    connector = FECBulkConnector(
        _files(),
        downloader=lambda _spec: pytest.fail("downloaded"),
        manifest_path=tmp_path / "manifest.json",
    )
    monkeypatch.setattr(
        "opendiscourse_research.ingestion.fec_bulk.storage_preview",
        lambda objects, **_k: {
            "approved": True,
            "reason": "enough capacity",
            "objects": [item.__dict__ for item in objects],
        },
    )
    ctx = connector.plan(
        connector.select(
            connector.discover(ConnectorContext(source_id=connector.source_id))
        )
    )
    assert ctx.plan_id == "fec-2023-2024-pilot"
    assert [item["filename"] for item in connector.manifest["items"]] == [
        "cn24.zip",
        "cm24.zip",
        "ccl24.zip",
        "pas224.zip",
    ]
    assert (tmp_path / "manifest.json").is_file()


def test_unapproved_transfer_stops_after_plan_without_artifacts_or_stage(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[object] = []
    connector = FECBulkConnector(
        _files(),
        downloader=lambda spec: calls.append(spec) or Path("never"),
        manifest_path=tmp_path / "manifest.json",
    )
    monkeypatch.setattr(
        "opendiscourse_research.ingestion.fec_bulk.storage_preview",
        lambda *_a, **_k: {"approved": True, "reason": "enough capacity"},
    )
    with pytest.raises(RuntimeError, match="not transfer-approved"):
        run_connector(connector)
    assert calls == []


def test_capacity_failure_stops_before_transfer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    connector = FECBulkConnector(
        _files(),
        downloader=lambda _spec: pytest.fail("downloaded"),
        manifest_path=tmp_path / "manifest.json",
    )
    monkeypatch.setattr(
        "opendiscourse_research.ingestion.fec_bulk.storage_preview",
        lambda *_a, **_k: {"approved": False, "reason": "insufficient capacity"},
    )
    with pytest.raises(RuntimeError, match="capacity gate"):
        run_connector(connector)


def test_connector_uses_the_ten_stage_protocol() -> None:
    assert isinstance(FECBulkConnector(_files()), Connector)


def test_pas2_parser_and_source_master_parser_reject_malformed_rows() -> None:
    assert FIELDS["pas2"][16] == "cand_id"
    assert parse_row("pas2", ["x"] * 22)["cand_id"] == "x"
    assert parse_row("candidate", ["x"] * 15)["cand_id"] == "x"
    with pytest.raises(ValueError, match="expected 22"):
        parse_row("pas2", ["x"])


def test_fixture_discovery_requires_an_explicit_directory(tmp_path: Path) -> None:
    (tmp_path / "pas224.zip").write_bytes(b"fixture")
    assert discover_family("pas2", tmp_path)[0]["bytes"] == 7
    assert discover_family("pas2", tmp_path / "not-present") == []


def test_approved_fixture_archives_reuse_evidence_reconcile_and_resume(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A second managed run reuses retained evidence and reports existing stage rows."""
    files: list[FECBulkFile] = []
    for item in _files():
        archive_path = tmp_path / item.filename
        with ZipFile(archive_path, "w") as archive:
            archive.writestr(item.member, "|".join(["FEC1"] * len(item.fields)) + "\n")
        files.append(replace(item, bytes=archive_path.stat().st_size))

    evidence: dict[str, dict[str, object]] = {}
    downloads: list[str] = []

    def download(spec):
        source = tmp_path / spec.filename.rsplit("/", 1)[-1]
        digest = sha256(source.read_bytes()).hexdigest()
        path = source.with_name(f"{source.stem}.{digest}{source.suffix}")
        source.replace(path)
        downloads.append(spec.artifact_key)
        evidence[spec.artifact_key] = {
            "artifact_id": spec.artifact_key,
            "remote_url": spec.url,
            "local_path": str(path),
            "checksum_sha256": digest,
        }
        return path

    class FakeRun:
        def __init__(self):
            self.run_id = "fec-run"
            self.parameters: dict[str, object] = {}
            self.targets: list[dict[str, object]] = []
            self.cursor: dict[str, object] = {}
            self.record_count = 0

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def update_parameters(self, **values):
            self.parameters.update(values)

        def record_target(self, _target, _coverage_key, **counts):
            self.targets.append(counts)

        def checkpoint(self, cursor):
            self.cursor = cursor

    class Cursor:
        def __init__(self):
            self.sql = ""

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, sql, _params):
            self.sql = sql

        def fetchall(self):
            return [("FEC1",)]

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def cursor(self):
            return Cursor()

    stage_calls = 0

    def stage(_artifact_id, _family, _path, _member):
        nonlocal stage_calls
        stage_calls += 1
        # The second pass sees one existing row rather than inserting it again.
        return (1, 1 if stage_calls <= 4 else 0, {"FEC1", "FEC-MISSING"})

    monkeypatch.setattr(
        "opendiscourse_research.ingestion.fec_bulk.IngestionRun", FakeRun
    )
    monkeypatch.setattr(
        "opendiscourse_research.ingestion.fec_bulk.current_artifacts",
        lambda _dataset: evidence,
    )
    monkeypatch.setattr(
        "opendiscourse_research.ingestion.fec_bulk.storage_preview",
        lambda *_a, **_k: {"approved": True, "reason": "enough capacity"},
    )
    monkeypatch.setattr("opendiscourse_research.ingestion.fec_bulk._stage_rows", stage)
    monkeypatch.setattr("opendiscourse_research.ingestion.fec_bulk.connect", Connection)

    first = FakeRun()
    first_ctx = run_connector(
        FECBulkConnector(
            files,
            transfer_approved=True,
            downloader=download,
            manifest_path=tmp_path / "first.json",
        ),
        run=first,
    )
    second = FakeRun()
    second_ctx = run_connector(
        FECBulkConnector(
            files,
            transfer_approved=True,
            downloader=download,
            manifest_path=tmp_path / "second.json",
        ),
        run=second,
    )

    assert downloads == [item.artifact_key for item in files]
    assert first_ctx.extras["identifier_bridge"] == {
        "candidate_ids": 2,
        "resolved": 1,
        "unresolved": 1,
    }
    assert second_ctx.extras["reconciliation"]["pas2"] == {
        "parsed": 1,
        "inserted": 0,
        "existing": 1,
    }
    assert first.cursor["completed"] == [item.artifact_key for item in files]
    assert all(target["parsed"] == 1 for target in first.targets)
