"""SQL for the federal court case index in ``core.document``."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg.types.json import Jsonb

DOCUMENT_TYPE = "federal_court_case"
_DETAIL = ("court_code", "court_type", "court_state", "case_number", "case_kind", "publisher_modified")


def save_cases(conn: psycopg.Connection, cases: list[dict[str, Any]], artifact_id: str) -> dict[str, int]:
    """Insert cases and update those GovInfo changed since; returns inserted and updated counts."""
    with conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE case_in (package_id text, title text, issued date, detail jsonb) ON COMMIT DROP")
        with cur.copy("COPY case_in FROM STDIN") as copy:
            for case in cases:
                copy.write_row((case["package_id"], case["title"], case["date"], Jsonb({k: case[k] for k in _DETAIL})))
        row = cur.execute(
            """
            WITH saved AS (
                INSERT INTO core.document AS d (document_type, source_key, title, published_at, canonical_url, artifact_id, metadata)
                SELECT %s, package_id, title, issued::timestamp AT TIME ZONE 'UTC',
                       'https://www.govinfo.gov/app/details/' || package_id, %s, detail
                FROM case_in
                ON CONFLICT (document_type, source_key) DO UPDATE SET title = EXCLUDED.title, published_at = EXCLUDED.published_at,
                    artifact_id = EXCLUDED.artifact_id, metadata = EXCLUDED.metadata
                WHERE d.metadata->>'publisher_modified' IS DISTINCT FROM EXCLUDED.metadata->>'publisher_modified'
                RETURNING (xmax = 0) AS inserted
            )
            SELECT count(*) FILTER (WHERE inserted) AS inserted, count(*) FILTER (WHERE NOT inserted) AS updated FROM saved
            """,
            (DOCUMENT_TYPE, artifact_id),
        ).fetchone()
    assert row is not None
    return {"inserted": row["inserted"], "updated": row["updated"]}
