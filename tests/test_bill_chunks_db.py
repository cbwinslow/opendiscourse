"""Database contract for ``chunk-bills``: idempotency, stale bytes, missing artifacts, rebuild.

Uses Congress 997, which does not exist, and removes every row it creates.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.bill_chunks import chunk_bills
from opendiscourse_research.ingestion.bill_text import SOURCE_ID, artifact_key
from opendiscourse_research.repositories.legislation import register_artifact

pytestmark = pytest.mark.db

XML = (
    b"<bill><legis-body><section id='A'><enum>1.</enum><header>Short title</header>"
    b"<text>This Act may be cited as the Test Act.</text></section>"
    b"<section id='B'><enum>2.</enum><text>Second section text.</text></section>"
    b"</legis-body></bill>"
)
MEMBER = "BILLS-997hr1ih.xml"


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        try:
            yield
        finally:
            _clean()


def _clean() -> None:
    with connect() as conn:
        conn.execute(
            "DELETE FROM core.document_chunk WHERE document_id IN "
            "(SELECT document_id FROM core.document WHERE congress = 997)"
        )
        conn.execute("DELETE FROM core.document WHERE congress = 997")
        conn.execute("DELETE FROM ingest.artifact WHERE artifact_key LIKE 'BILLS-997-%'")
        conn.commit()


@pytest.fixture(autouse=True)
def _fresh(database: None) -> Iterator[None]:
    _clean()
    yield
    _clean()


def _seed(tmp_path: Path, xml: bytes = XML, doc_checksum: bytes | None = None) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(MEMBER, xml)
    data = buf.getvalue()
    checksum = hashlib.sha256(data).hexdigest()
    path = tmp_path / f"BILLS-997-1-hr.{checksum}.zip"
    path.write_bytes(data)
    artifact = register_artifact(
        SOURCE_ID,
        "https://example.invalid/x.zip",
        str(path),
        artifact_key(997, 1, "hr"),
        checksum_sha256=checksum,
        bytes_downloaded=len(data),
    )
    with connect() as conn:
        conn.execute(
            "INSERT INTO core.document (document_type, source_key, title, checksum_sha256, artifact_id, "
            "version_code, congress, session, bill_type, bill_number, source_member, metadata) "
            "VALUES ('govinfo_bill_text', '1/BILLS-997hr1ih.xml', 't', %s, %s, 'ih', 997, 1, 'hr', "
            "'1', %s, '{\"bill_stage\": \"Introduced in House\"}')",
            (hashlib.sha256(doc_checksum or xml).hexdigest(), artifact["artifact_id"], MEMBER),
        )
        conn.commit()


def _count() -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT count(*) AS n FROM core.document_chunk c JOIN core.document d USING "
            "(document_id) WHERE d.congress = 997"
        ).fetchone()
    return row["n"]


def test_chunks_documents_with_provenance_and_is_idempotent(tmp_path: Path) -> None:
    _seed(tmp_path)
    with connect() as conn:
        first = chunk_bills(conn, congresses=[997])
        second = chunk_bills(conn, congresses=[997])
        meta = conn.execute(
            "SELECT c.metadata FROM core.document_chunk c JOIN core.document d USING "
            "(document_id) WHERE d.congress = 997 ORDER BY ordinal LIMIT 1"
        ).fetchone()["metadata"]
    assert first["documents_chunked"] == 1 and first["chunks_written"] == 2
    assert first["failures"] == []
    assert second["documents_selected"] == 0 and _count() == 2
    assert meta["source_artifact_sha256"] and meta["bill_stage"] == "Introduced in House"
    assert meta["section_number"] == "1." and meta["bill_type"] == "hr"


def test_stale_member_bytes_are_reported_not_chunked(tmp_path: Path) -> None:
    _seed(tmp_path, doc_checksum=b"different bytes from when the document was loaded")
    with connect() as conn:
        report = chunk_bills(conn, congresses=[997])
    assert report["documents_chunked"] == 0 and _count() == 0
    assert "stale" in report["failures"][0]["reason"]


def test_missing_artifact_is_a_reported_failure(tmp_path: Path) -> None:
    _seed(tmp_path)
    with connect() as conn:
        conn.execute(
            "UPDATE ingest.artifact SET status = 'failed' WHERE artifact_key LIKE 'BILLS-997-%'"
        )
        conn.commit()
        report = chunk_bills(conn, congresses=[997])
    assert "no usable artifact" in report["failures"][0]["reason"] and _count() == 0


def test_rebuild_replaces_chunks_without_duplicating(tmp_path: Path) -> None:
    _seed(tmp_path)
    with connect() as conn:
        chunk_bills(conn, congresses=[997])
        again = chunk_bills(conn, congresses=[997], rebuild=True)
    assert again["documents_chunked"] == 1 and _count() == 2


def test_fulltext_index_exists(database: None) -> None:
    """Clause text is covered by the GIN full-text index the search surface relies on."""
    with connect() as conn:
        row = conn.execute(
            "SELECT indexdef FROM pg_indexes WHERE schemaname = 'core' "
            "AND indexname = 'document_chunk_text_fts_idx'"
        ).fetchone()
    assert row is not None
    indexdef = row["indexdef"]
    assert "gin" in indexdef.lower()
    assert "to_tsvector('english'::regconfig, text)" in indexdef
