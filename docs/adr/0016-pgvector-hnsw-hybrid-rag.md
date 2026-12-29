# ADR 0016: Hybrid RAG Bill Search with PostgreSQL FTS + Local `pgvector` HNSW

- **Status:** Proposed (2026-12-29)
- **Linear:** `CLO-317` (`opendiscourse.com` / `P-CLO-1`)
- **Context:** `core.document_chunk` already holds **~7.22 million** searchable legislative text chunks (**17 GB**) with a **2.5 GB GIN full-text index** (`document_chunk_text_fts_idx`). `core.embedding` exists with **0 rows** (`vector_values` is `real[]` for portability), and **`pgvector 0.8.5`** is already installed live on PostgreSQL 17.

## Decision

Use **Hybrid RAG inside PostgreSQL** — combining lexical full-text search (FTS) and local, open-source semantic embeddings via **Reciprocal Rank Fusion (RRF)**:

1. **Keep FTS as the exact-citation backbone:** `document_chunk_text_fts_idx` handles bill numbers, section references, agency names, and dollar figures with zero embedding cost.
2. **Add a dedicated `pgvector` column + HNSW index via Alembic** (keeping `real[]` only until migration completes, or storing `embedding vector(384)` / `vector(768)` depending on the chosen open-source model in a sidecar table `core.document_chunk_embedding` so existing portable schemas remain unbroken).
3. **Generate embeddings locally with free, open-source models** (e.g., `BAAI/bge-small-en-v1.5` at 384 dims or `nomic-embed-text` at 768 dims via `sentence-transformers` or Ollama) — **no paid embedding API fees**.
4. **Combine FTS top-K and vector top-K with RRF** (`score = sum(1 / (k + rank))`, `k = 60`), always returning the exact clause text, `bill_id`, `congress`, `section_number`, and canonical GovInfo URL.
5. **Roll out in two phases:**
   - **Phase 1 (prototype):** Embed **119th Congress** bill chunks only, evaluate recall/latency on 25 representative policy questions, and verify HNSW build time and disk footprint.
   - **Phase 2 (full corpus):** Backfill remaining Congresses as a resumable background job keyed by `(chunk_id, model_name)`.

## Consequences

- **Positive:** One database (matches ADR 0001 / Postgres-only architecture); zero external vector-DB ops; zero recurring API cost; grounded, verifiable citations on every answer.
- **Negative / Risks:** Storing 7.22M × 384-dim `float32` vectors requires ~11 GB raw + HNSW index overhead (~15–25 GB total — comfortably within 882 GB free disk). Embedding CPU time is significant on the full corpus without a GPU; Phase 1 measures real throughput first.
- **Security & Provenance:** Embeddings are derived indexes only; they never replace `core.document_chunk` or retained SHA-256 artifacts, and answers must always cite exact source chunks.

## Alternatives Considered

- **External vector database (Qdrant / Milvus / Pinecone):** *Not chosen now, because* it adds a second operational store and violates the single-PostgreSQL architecture (`AGENTS.md`); *revisit if* `pgvector` HNSW latency or index build time exceeds interactive budgets at 7M+ chunks.
- **Paid cloud embedding APIs (OpenAI / Cohere / Gemini batch):** *Not chosen now, because* project policy mandates free & open-source tooling unless the operator explicitly approves paid tiers; *revisit if* local embedding throughput blocks timely coverage and the operator approves a budget.
- **FTS-only (no embeddings):** *Not chosen now, because* lexical search misses conceptual/synonym queries (e.g., `"clean water lead pipes"` vs `"SDWA service line replacement"`); *revisit if* the Phase 1 prototype shows marginal recall improvement over existing GIN FTS + `pg_trgm`.
