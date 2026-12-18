"""SQL for bill-clause chunks: pick documents to chunk and store the derived rows."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from psycopg.types.json import Jsonb

SELECT_DOCUMENTS = """
SELECT d.document_id, d.source_member, d.congress, d.session, d.bill_type, d.bill_number,
       d.version_code, d.checksum_sha256, d.metadata->>'bill_stage' AS bill_stage
FROM core.document d
WHERE d.document_type = 'govinfo_bill_text'
  AND (%(congresses)s::int[] IS NULL OR d.congress = ANY(%(congresses)s::int[]))
  AND (%(rebuild)s OR NOT EXISTS (
        SELECT 1 FROM core.document_chunk c WHERE c.document_id = d.document_id))
ORDER BY d.congress, d.session, d.bill_type, d.document_id
LIMIT %(limit)s
"""

EMBEDDED = """
SELECT 1 FROM core.embedding e JOIN core.document_chunk c ON c.chunk_id = e.chunk_id
WHERE c.document_id = %s LIMIT 1
"""

DELETE_CHUNKS = "DELETE FROM core.document_chunk WHERE document_id = %s"

INSERT_CHUNK = """
INSERT INTO core.document_chunk (document_id, ordinal, text, token_count, checksum_sha256, metadata)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT DO NOTHING
"""


def select_documents(
    conn: Any, congresses: Sequence[int] | None, limit: int | None, rebuild: bool
) -> list[dict[str, Any]]:
    """Bill-text documents still without chunks (or all of them when rebuilding)."""
    params = {
        "congresses": list(congresses) if congresses else None,
        "limit": limit,
        "rebuild": rebuild,
    }
    return conn.execute(SELECT_DOCUMENTS, params).fetchall()


def has_embeddings(conn: Any, document_id: Any) -> bool:
    """True when any chunk of the document already has an embedding (rebuild would orphan it)."""
    return conn.execute(EMBEDDED, (document_id,)).fetchone() is not None


def replace_chunks(
    conn: Any, document_id: Any, chunks: Sequence[Any], *, rebuild: bool
) -> int:
    """Insert one document's chunks atomically; rebuild first removes its derived chunks."""
    with conn.transaction():
        if rebuild:
            conn.execute(DELETE_CHUNKS, (document_id,))
        with conn.cursor() as cur:
            cur.executemany(
                INSERT_CHUNK,
                [
                    (
                        document_id,
                        c.ordinal,
                        c.text,
                        c.token_count,
                        c.checksum_sha256,
                        Jsonb(c.metadata),
                    )
                    for c in chunks
                ],
            )
    return len(chunks)
