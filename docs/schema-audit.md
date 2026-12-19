# Index and schema audit

`research-db schema-audit` reads Postgres catalog statistics only (no table scans, no changes) and lists:
largest tables, unused indexes (>= 8 MB), duplicate indexes, foreign keys with no covering index, tables
without a primary key, big tables read mostly by sequential scan, tables with over 20% dead rows, tables never
analyzed, column-type smells (text named like a date, `timestamp` without zone, `money`), and the search
indexes (GIN/GiST/BRIN/vector). `--json` gives machine output.

Reading it safely:
- "Unused" means no scans since the statistics reset; a yearly report or constraint check may still need it.
  Prove a drop with `EXPLAIN` on the real query first, and ship the drop as an adoption-safe migration.
- A foreign key without an index only matters if you join or delete by that column. Provenance columns
  (`source_artifact_id`, `source_payload_id`, `run_id`) usually do not need one.
- Type smells are name-based guesses for a human to check.
- Searching: full-text uses `core.document_chunk_text_fts_idx` (query with the same `to_tsvector('english', text)`
  expression); ask `schema-audit` for the rest.
