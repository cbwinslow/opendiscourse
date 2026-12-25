# ADR 0007: Coverage-first loading and storage tiers

Status: accepted (operator direction 2026-12-19). **Amended 2026-12-19: one database. PostgreSQL only; the cold Parquet/DuckDB tier (decision 3) is NOT adopted and stays a measured-need option.** Supersedes the story-by-story slicing habit; keeps ADR 0001/0002.

## Decision
1. Plan every source for its full publisher history before coding (`inventory/charters/`, `docs/MASTER-PLAN.md`).
2. Facts keep every vintage; marts are parameterised views.
3. Three storage tiers: hot Postgres, warm stage plus retained files, cold Parquet queried by DuckDB, all registered in the catalog.
4. Official-government bulk downloads are pre-approved inside a size budget (see `AGENTS.md`); everything else asks.

## Options weighed
| Option | For | Against | Downstream |
|---|---|---|---|
| A. Everything in Postgres | One query engine, simple joins, one backup | 100 M+ row tables slow to load/index; ACS bulk alone is 128 GB; backups and restore time grow | Disk pressure sooner; indexes dominate size |
| B. Hot Postgres + cold Parquet/DuckDB (chosen) | Strong compression (often 5-10x on columnar data), fast scans, cheap rebuild, portable for other users; Postgres stays lean | Two engines; cross-engine joins need a view or foreign table; one more thing to document | Exports and `bootstrap` profiles can ship Parquet; marts read both |
| C. Move everything to DuckDB | Smallest footprint | Loses PostGIS, constraints, concurrent writers, the existing Connector/provenance tables and PostgREST | Rewrite of the warehouse; rejected |
Chosen B. Revisit if cross-engine joins prove slow; first remedy is materialising the needed slice into Postgres.

## Consequences
New `parquet` Connector base and catalog registration (Wave 0); capacity preview reports free space after load; evidence files are never deleted to save space (ADR 0015 proposes one opt-in exception).

## Amendment: one database (operator, 2026-12-19)
The operator wants a single database and uses DataGrip. Decision: PostgreSQL only. Compression levers, cheapest first:
1. `ALTER TABLE ... SET (toast_tuple_target)` and `default_toast_compression = lz4` (PostgreSQL 17 here defaults to `pglz`; lz4 is faster and usually smaller for large text such as debate and bill text). Applies to new values.
2. Keep wide numeric series packed (already done for ACS), and drop unused indexes (`research-db schema-audit`).
3. Partition very large facts by year so old partitions can be compressed, moved to another disk, or detached.
4. Volume-level compression (btrfs `compress=zstd` or ZFS `lz4`/`zstd`) on a separate volume for the PostgreSQL data directory or tablespace; the host is ext4 today, so this is a storage change, not a database change.
5. Columnar extensions (Citus columnar, pg_duckdb) are not installed here; evaluate only if 1-4 fail.
ClickHouse and DuckDB are not adopted: they lack PostGIS, row-level constraints and the existing provenance/Connector tables, and a second engine doubles operations. DataGrip supports DuckDB through a JDBC driver (believed, unverified), but SQL dialect differences apply (DuckDB is not PostgreSQL-compatible in full).

## Amendment: PostgreSQL only is final; TimescaleDB for large tables (operator, 2026-12-23)
The operator confirmed one database and asked for TimescaleDB compression. This replaces lever 5 above and closes the Parquet option.
Measured on samples: 9 times smaller for PUMS, 12 for FEC rows, 27 for business rows, 5.7 for awards, with no value changed. It must stay optional
for people who clone the project. Design, limits and order: `docs/superpowers/specs/2026-12-23-postgres-only-storage-design.md`.
