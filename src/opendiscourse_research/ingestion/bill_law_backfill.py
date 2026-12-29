"""Fill in the laws that older bills became, from Congress.gov records already kept. Downloads nothing.

Bills loaded before the loader read the ``laws`` field have no law. Their kept detail record names it.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from psycopg import Connection

from .congress_bills import SOURCE_ID, bill_laws

_CANDIDATES = """
SELECT b.bill_id, b.legislative_session AS congress, a.artifact_id, a.local_path
FROM core.bill b
LEFT JOIN ingest.current_artifact a ON a.dataset_id = %(source)s
  AND a.artifact_key = b.legislative_session || '/' || lower(b.bill_type) || '/' || b.bill_number || '/detail'
WHERE b.jurisdiction = 'us' AND b.metadata->>'source' = %(source)s AND (b.latest_action ~* '(public|private) law'
    OR EXISTS (SELECT 1 FROM core.bill_action s WHERE s.bill_id = b.bill_id AND s.description ~* '^became (public|private) law'))
  AND NOT EXISTS (SELECT 1 FROM core.bill_law l WHERE l.bill_id = b.bill_id)
"""
_UPSERT = Path(__file__).resolve().parents[3] / "sql" / "query" / "legislation" / "upsert_bill_law.sql"


def backfill_laws(conn: Connection, report: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    """Save every law found; bills whose record names none are counted, never guessed from the action text."""
    statement = _UPSERT.read_text(encoding="utf-8")
    saved: Counter[str] = Counter()
    without: Counter[str] = Counter()
    unreadable = []
    bills = conn.execute(_CANDIDATES, {"source": SOURCE_ID}).fetchall()
    for done, row in enumerate(bills, start=1):
        if done % 500 == 0:
            report(f"{done:,} of {len(bills):,} bills")
        try:
            if row["local_path"] is None:
                raise OSError("no kept detail record")
            record = json.loads(Path(row["local_path"]).read_bytes())
        except (OSError, ValueError) as exc:
            unreadable.append(f"{row['bill_id']}: {exc}")
            continue
        laws = bill_laws(record.get("bill", record))
        for law in laws:
            conn.execute(statement, {**law, "bill_id": row["bill_id"], "source_artifact_id": row["artifact_id"]})
        (saved if laws else without)[row["congress"]] += 1
    conn.commit()
    return {"bills_linked_to_a_law": dict(sorted(saved.items())), "record_names_no_law": dict(sorted(without.items())), "unreadable": unreadable}
