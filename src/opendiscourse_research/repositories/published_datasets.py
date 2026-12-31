"""SQL for ``catalog.published_dataset``: replace one agency's list, and search all of them."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from psycopg.types.json import Jsonb

COLUMNS = ("record_key", "title", "publisher", "description", "keywords", "modified", "years", "licence", "access", "page_url",
           "file_urls", "formats", "join_keys", "record", "other_records", "listed")
_SET = ", ".join(f"{c} = excluded.{c}" for c in (*COLUMNS[1:], "source_artifact_id"))
_CHANGED = "(d.record, d.other_records, d.listed) IS DISTINCT FROM (excluded.record, excluded.other_records, excluded.listed) OR d.removed_at IS NOT NULL"
_DERIVED = " OR ".join(f"d.{c} IS DISTINCT FROM excluded.{c}" for c in COLUMNS[1:13])


def lock_list(conn: Any, dataset_id: str, artifact_key: str) -> None:
    """Let one load at a time decide about a list, until its transaction ends. ``register_artifact`` takes the same lock."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"{dataset_id}\x1f{artifact_key}",))


def held(conn: Any, catalog: str) -> int:
    """How many datasets of this list we show as published now."""
    return int(conn.execute("SELECT count(*) AS n FROM catalog.published_dataset WHERE catalog = %s AND removed_at IS NULL", (catalog,)).fetchone()["n"])


def store_list(conn: Any, catalog: str, rows: Iterable[dict[str, Any]], artifact_id: Any, *, complete: bool) -> dict[str, int]:
    """Bring one agency's rows up to its new list. Only a ``complete`` list marks what it no longer names as removed."""
    conn.execute(f"CREATE TEMP TABLE IF NOT EXISTS _published AS SELECT {', '.join(COLUMNS)} FROM catalog.published_dataset WITH NO DATA")
    conn.execute("TRUNCATE _published")
    with conn.cursor() as cur, cur.copy(f"COPY _published ({', '.join(COLUMNS)}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row([Jsonb(row[c]) if c in ("record", "other_records") and row[c] is not None else row[c] for c in COLUMNS])
    before = {r["changed"]: r["n"] for r in conn.execute(
        "SELECT (d.record_key IS NOT NULL) AS changed, count(*) AS n FROM _published p LEFT JOIN catalog.published_dataset d ON d.catalog = %s AND d.record_key = p.record_key GROUP BY 1", (catalog,))}
    # changed_at moves only when the agency's own entry differs; a better reading of the same entry by newer code does not count as news
    written = conn.execute(
        f"INSERT INTO catalog.published_dataset AS d (catalog, {', '.join(COLUMNS)}, source_artifact_id) SELECT %s, {', '.join(COLUMNS)}, %s FROM _published "
        f"ON CONFLICT (catalog, record_key) DO UPDATE SET {_SET}, removed_at = NULL, changed_at = CASE WHEN {_CHANGED} THEN now() ELSE d.changed_at END "
        f"WHERE {_CHANGED} OR {_DERIVED}", (catalog, artifact_id)).rowcount
    removed = 0
    if complete:
        removed = conn.execute(
            "UPDATE catalog.published_dataset d SET removed_at = now() WHERE catalog = %s AND removed_at IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM _published p WHERE p.record_key = d.record_key)", (catalog,)).rowcount
    new = before.get(False, 0)
    return {"new": new, "changed": written - new, "unchanged": before.get(True, 0) - (written - new), "removed": removed}


def search_published(conn: Any, words: list[str], *, keys: list[str] | None = None, limit: int = 25) -> dict[str, Any]:
    """Datasets whose entry holds every word, title matches first. ``enroll`` finds ``enrollment``, as in the search of our own data."""
    terms = [part for word in words for part in "".join(c if c.isalnum() else " " for c in word).split()]
    if not terms:
        raise ValueError("give at least one word, for example: medicaid enrollment")
    rows = conn.execute(
        "SELECT catalog, record_key, title, publisher, modified, years, page_url, file_urls, formats, join_keys, count(*) OVER () AS found "
        "FROM catalog.published_dataset, to_tsquery('english', %(query)s) q WHERE search @@ q AND removed_at IS NULL AND join_keys @> %(keys)s::text[] "
        "ORDER BY ts_rank(search, q) DESC, cardinality(join_keys) DESC, title, catalog, record_key LIMIT %(limit)s",
        {"query": " & ".join(f"{term}:*" for term in terms), "keys": keys or [], "limit": limit}).fetchall()
    listed = conn.execute("SELECT count(*) AS n FROM catalog.published_dataset WHERE removed_at IS NULL").fetchone()["n"]
    return {"listed": listed, "found": rows[0]["found"] if rows else 0, "datasets": [{k: v for k, v in row.items() if k != "found"} for row in rows]}
