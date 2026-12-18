"""Read-only catalog queries for the schema and index audit (no table scans)."""

SCOPE = """
    n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
    AND n.nspname NOT LIKE 'pg\\_%%'
"""

LARGEST_TABLES = f"""
SELECT n.nspname AS schema, c.relname AS table,
       c.reltuples::bigint AS approx_rows,
       pg_total_relation_size(c.oid) AS total_bytes,
       pg_indexes_size(c.oid) AS index_bytes
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p') AND {SCOPE}
ORDER BY total_bytes DESC LIMIT %(limit)s
"""

UNUSED_INDEXES = f"""
SELECT s.schemaname AS schema, s.relname AS table, s.indexrelname AS index,
       pg_relation_size(s.indexrelid) AS bytes, s.idx_scan AS scans
FROM pg_stat_user_indexes s
JOIN pg_index i ON i.indexrelid = s.indexrelid
JOIN pg_namespace n ON n.nspname = s.schemaname
WHERE s.idx_scan = 0 AND NOT i.indisunique AND NOT i.indisprimary AND {SCOPE}
  AND pg_relation_size(s.indexrelid) >= %(min_bytes)s
ORDER BY bytes DESC LIMIT %(limit)s
"""

DUPLICATE_INDEXES = f"""
SELECT n.nspname AS schema, t.relname AS table,
       array_agg(ic.relname ORDER BY ic.relname) AS indexes,
       sum(pg_relation_size(i.indexrelid))::bigint AS bytes
FROM pg_index i
JOIN pg_class ic ON ic.oid = i.indexrelid
JOIN pg_class t ON t.oid = i.indrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
WHERE {SCOPE}
GROUP BY n.nspname, t.relname, i.indrelid, i.indkey::text, i.indclass::text,
         i.indoption::text, i.indcollation::text, i.indisunique,
         coalesce(pg_get_expr(i.indpred, i.indrelid), ''),
         coalesce(pg_get_expr(i.indexprs, i.indrelid), '')
HAVING count(*) > 1
ORDER BY bytes DESC LIMIT %(limit)s
"""

FOREIGN_KEYS_WITHOUT_INDEX = f"""
SELECT n.nspname AS schema, t.relname AS table, con.conname AS constraint,
       (SELECT array_agg(a.attname ORDER BY k.ord)
          FROM unnest(con.conkey) WITH ORDINALITY k(attnum, ord)
          JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum) AS columns,
       t.reltuples::bigint AS approx_rows
FROM pg_constraint con
JOIN pg_class t ON t.oid = con.conrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
WHERE con.contype = 'f' AND {SCOPE}
  AND NOT EXISTS (
    SELECT 1 FROM pg_index i
    WHERE i.indrelid = con.conrelid AND i.indisvalid AND i.indpred IS NULL
      AND i.indnkeyatts >= cardinality(con.conkey)
      AND (SELECT array_agg(k ORDER BY k)
             FROM unnest((i.indkey::int2[])[0:cardinality(con.conkey) - 1]) AS k)
        = (SELECT array_agg(k ORDER BY k) FROM unnest(con.conkey) AS k)
  )
ORDER BY approx_rows DESC LIMIT %(limit)s
"""

TABLES_WITHOUT_PRIMARY_KEY = f"""
SELECT n.nspname AS schema, c.relname AS table, c.reltuples::bigint AS approx_rows
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p') AND {SCOPE}
  AND NOT EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.oid AND i.indisprimary)
ORDER BY approx_rows DESC LIMIT %(limit)s
"""

SEQ_SCAN_HEAVY = f"""
SELECT s.schemaname AS schema, s.relname AS table, s.seq_scan, s.idx_scan,
       s.n_live_tup AS live_rows
FROM pg_stat_user_tables s JOIN pg_namespace n ON n.nspname = s.schemaname
WHERE {SCOPE} AND s.n_live_tup >= %(min_rows)s
  AND s.seq_scan > 10 * greatest(coalesce(s.idx_scan, 0), 1)
ORDER BY s.seq_scan * s.n_live_tup DESC LIMIT %(limit)s
"""

DEAD_TUPLES = f"""
SELECT s.schemaname AS schema, s.relname AS table, s.n_live_tup AS live_rows,
       s.n_dead_tup AS dead_rows, s.last_autovacuum, s.last_autoanalyze
FROM pg_stat_user_tables s JOIN pg_namespace n ON n.nspname = s.schemaname
WHERE {SCOPE} AND s.n_live_tup >= 10000 AND s.n_dead_tup > 0.2 * s.n_live_tup
ORDER BY s.n_dead_tup DESC LIMIT %(limit)s
"""

NEVER_ANALYZED = f"""
SELECT s.schemaname AS schema, s.relname AS table, s.n_live_tup AS live_rows
FROM pg_stat_user_tables s JOIN pg_namespace n ON n.nspname = s.schemaname
WHERE {SCOPE} AND s.last_analyze IS NULL AND s.last_autoanalyze IS NULL
  AND s.n_live_tup > 0
ORDER BY s.n_live_tup DESC LIMIT %(limit)s
"""

# Heuristic column-type smells, from names only; each needs human judgement.
TYPE_SMELLS = f"""
SELECT n.nspname AS schema, c.relname AS table, a.attname AS column,
       format_type(a.atttypid, a.atttypmod) AS type,
       CASE
         WHEN a.atttypid = 'text'::regtype AND a.attname ~ '(_date|_at|_on)$'
           THEN 'text column named like a date'
         WHEN a.atttypid = 'timestamp'::regtype
           THEN 'timestamp without time zone'
         WHEN a.atttypid = 'money'::regtype THEN 'money type'
         WHEN a.atttypid = 'text'::regtype AND a.attname ~ '(^|_)(year|congress|cycle)$'
           THEN 'text column named like a number'
       END AS smell
FROM pg_attribute a
JOIN pg_class c ON c.oid = a.attrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE a.attnum > 0 AND NOT a.attisdropped AND c.relkind IN ('r', 'p') AND {SCOPE}
  AND (
    (a.atttypid = 'text'::regtype AND a.attname ~ '(_date|_at|_on)$')
    OR a.atttypid = 'timestamp'::regtype OR a.atttypid = 'money'::regtype
    OR (a.atttypid = 'text'::regtype AND a.attname ~ '(^|_)(year|congress|cycle)$')
  )
ORDER BY n.nspname, c.relname, a.attname LIMIT %(limit)s
"""

SEARCH_INDEXES = f"""
SELECT n.nspname AS schema, t.relname AS table, ic.relname AS index,
       am.amname AS method, pg_relation_size(i.indexrelid) AS bytes,
       pg_get_indexdef(i.indexrelid) AS definition
FROM pg_index i
JOIN pg_class ic ON ic.oid = i.indexrelid
JOIN pg_class t ON t.oid = i.indrelid
JOIN pg_am am ON am.oid = ic.relam
JOIN pg_namespace n ON n.oid = t.relnamespace
WHERE am.amname IN ('gin', 'gist', 'brin', 'hnsw', 'ivfflat') AND {SCOPE}
ORDER BY bytes DESC LIMIT %(limit)s
"""
