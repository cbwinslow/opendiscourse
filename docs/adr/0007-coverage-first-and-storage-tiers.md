# ADR 0007: Coverage-first loading and storage tiers

Status: accepted (operator direction 2026-12-19). Supersedes the story-by-story slicing habit; keeps ADR 0001/0002.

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
New `parquet` Connector base and catalog registration (Wave 0); capacity preview reports free space after load; evidence files are never deleted to save space.
