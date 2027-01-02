import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Database,
  Download,
  ExternalLink,
  Eye,
  Loader2,
  Search,
  Settings,
  X,
} from "lucide-react";
import {
  apiClient,
  fmtNum,
  saveCsv,
  type DatasetBrowseResponse,
  type DatasetDetail,
  type TablePreview,
} from "../api";

export interface SavedView {
  label: string;
  path: string;
}

export interface BrowserSettings {
  pageSize: number;
  previewLimit: number;
  highlightCitations: boolean;
  savedViews: SavedView[];
}

export const DEFAULT_SETTINGS: BrowserSettings = {
  pageSize: 30,
  previewLimit: 25,
  highlightCitations: true,
  savedViews: [],
};

const CARD = "rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4";
const CONTROL =
  "rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-sm text-[var(--ink)] outline-none focus:border-[var(--accent)]";
const LABEL = "text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]";

function statusTone(status: string): string {
  if (status === "stored" || status === "done") return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
  if (status === "partial") return "border-amber-500/40 bg-amber-500/10 text-amber-300";
  if (status === "published") return "border-sky-500/40 bg-sky-500/10 text-sky-300";
  if (status === "excluded") return "border-rose-500/40 bg-rose-500/10 text-rose-300";
  return "border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]";
}

function StatusBadge({ status, label }: { status: string; label: string }) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${statusTone(status)}`}>
      {label}
    </span>
  );
}

/** Unified, polymorphic dataset browser for internal warehouse datasets and federal catalogs. */
export function DatasetBrowserPage({
  settings,
  onOpenDetail,
  onBack,
}: {
  settings: BrowserSettings;
  onOpenDetail: (kind: string, id: string) => void;
  onBack: () => void;
}) {
  const [q, setQ] = useState("");
  const [settledQ, setSettledQ] = useState("");
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("");
  const [catalog, setCatalog] = useState("");
  const [joinKey, setJoinKey] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<DatasetBrowseResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSettledQ(q);
      setOffset(0);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [q]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    apiClient
      .browseDatasets({
        q: settledQ,
        kind,
        status,
        catalog,
        join_key: joinKey,
        limit: settings.pageSize,
        offset,
      })
      .then((res) => {
        if (!active) return;
        setData(res);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Could not load datasets.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [settledQ, kind, status, catalog, joinKey, offset, settings.pageSize]);

  const facets = data?.facets;
  const total = data?.total ?? 0;
  const showingStart = total === 0 ? 0 : offset + 1;
  const showingEnd = Math.min(offset + settings.pageSize, total);

  function resetFilters() {
    setQ("");
    setSettledQ("");
    setKind("");
    setStatus("");
    setCatalog("");
    setJoinKey("");
    setOffset(0);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-sm text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
        >
          <ArrowLeft className="h-4 w-4" /> Back to search
        </button>
        {(q || kind || status || catalog || joinKey) && (
          <button
            type="button"
            onClick={resetFilters}
            className="text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] underline cursor-pointer"
          >
            Clear filters
          </button>
        )}
      </div>

      <header>
        <h1 className="font-editorial text-3xl font-bold">Dataset Browser</h1>
        <p className="mt-1 text-sm text-[var(--ink-muted)]">
          One unified catalog over ingested warehouse tables, planned inventory datasets, and published federal agency lists.
          Click any dataset to inspect its fields, provenance, and sample rows.
        </p>
      </header>

      {/* Filter Bar */}
      <section className={`${CARD} space-y-3`}>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--ink-muted)]" />
          <input
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Filter by name, publisher, topic, table, or field (e.g. medicaid, census, campaign finance)..."
            className="w-full rounded-md border border-[var(--border)] bg-[var(--bg)] py-2 pl-9 pr-3 text-sm text-[var(--ink)] outline-none focus:border-[var(--accent)]"
          />
        </div>
        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          <select
            aria-label="Source kind"
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
              setOffset(0);
            }}
            className={CONTROL}
          >
            <option value="">All kinds ({total})</option>
            <option value="internal">Internal warehouse & planned ({facets?.kinds.internal ?? 0})</option>
            <option value="provider_catalog">Active provider catalogs ({facets?.kinds.provider_catalog ?? 0})</option>
            <option value="published">Published federal catalogs ({facets?.kinds.published ?? 0})</option>
          </select>

          <select
            aria-label="Status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
            className={CONTROL}
          >
            <option value="">All statuses</option>
            {Object.entries(facets?.statuses || {}).map(([key, count]) => (
              <option key={key} value={key}>
                {key} ({count})
              </option>
            ))}
          </select>

          <select
            aria-label="Agency or source group"
            value={catalog}
            onChange={(e) => {
              setCatalog(e.target.value);
              setOffset(0);
            }}
            className={CONTROL}
          >
            <option value="">All catalogs & groups</option>
            {Object.entries(facets?.catalogs || {}).map(([key, count]) => (
              <option key={key} value={key}>
                {key} ({count})
              </option>
            ))}
          </select>

          <select
            aria-label="Join key"
            value={joinKey}
            onChange={(e) => {
              setJoinKey(e.target.value);
              setOffset(0);
            }}
            className={CONTROL}
          >
            <option value="">Any join key</option>
            {Object.entries(facets?.join_keys || {}).map(([key, count]) => (
              <option key={key} value={key}>
                {key} ({count})
              </option>
            ))}
          </select>
        </div>
      </section>

      {data?.warnings && data.warnings.length > 0 && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200">
          {data.warnings.map((w) => (
            <div key={w}>{w}</div>
          ))}
        </div>
      )}

      {error && <div className="rounded-lg border border-[var(--oppose)] bg-[var(--surface)] p-4 text-sm">{error}</div>}

      <div className="flex items-center justify-between text-xs text-[var(--ink-muted)]">
        <span>
          {loading ? (
            <span className="inline-flex items-center gap-1.5">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading datasets...
            </span>
          ) : (
            `Showing ${showingStart}–${showingEnd} of ${fmtNum(total)} datasets`
          )}
        </span>
        {total > settings.pageSize && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - settings.pageSize))}
              className={`${CONTROL} inline-flex items-center gap-1 disabled:opacity-40 cursor-pointer`}
            >
              <ChevronLeft className="h-3.5 w-3.5" /> Prev
            </button>
            <button
              type="button"
              disabled={offset + settings.pageSize >= total}
              onClick={() => setOffset(offset + settings.pageSize)}
              className={`${CONTROL} inline-flex items-center gap-1 disabled:opacity-40 cursor-pointer`}
            >
              Next <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* Results Grid */}
      <div className="grid gap-3 md:grid-cols-2">
        {(data?.items || []).map((item) => (
          <button
            key={item.uid}
            type="button"
            onClick={() => onOpenDetail(item.kind, item.id)}
            className={`${CARD} flex flex-col justify-between gap-3 text-left transition hover:border-[var(--accent)] cursor-pointer`}
          >
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono-id text-[11px] text-[var(--ink-muted)]">
                  {item.source_group} · {item.kind}
                </span>
                <StatusBadge status={item.status} label={item.status_label} />
              </div>
              <div className="font-semibold text-[var(--ink)]">{item.title}</div>
              {item.summary && <p className="line-clamp-2 text-xs text-[var(--ink-muted)]">{item.summary}</p>}
            </div>
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--ink-muted)]">
              {item.tables.length > 0 && (
                <span className="inline-flex items-center gap-1">
                  <Database className="h-3 w-3" /> {item.tables[0]}
                  {item.tables.length > 1 ? ` +${item.tables.length - 1}` : ""}
                </span>
              )}
              {item.field_count > 0 && <span>{item.field_count} fields</span>}
              {item.modified && <span>updated {item.modified}</span>}
              {item.formats.length > 0 && <span>{item.formats.slice(0, 3).join(", ")}</span>}
              {item.has_preview && (
                <span className="ml-auto inline-flex items-center gap-1 text-[var(--accent)]">
                  <Eye className="h-3 w-3" /> Preview available
                </span>
              )}
            </div>
          </button>
        ))}
      </div>

      {!loading && data && data.items.length === 0 && (
        <div className={`${CARD} text-center text-sm text-[var(--ink-muted)]`}>
          No datasets matched these filters. Try clearing one or searching with shorter words.
        </div>
      )}
    </div>
  );
}

/** Drill-down page for one dataset: metadata, fields, load/check status, and allowlisted table preview. */
export function DatasetDetailPage({
  kind,
  id,
  settings,
  onBack,
}: {
  kind: string;
  id: string;
  settings: BrowserSettings;
  onBack: () => void;
}) {
  const [detail, setDetail] = useState<DatasetDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<TablePreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [selectedTable, setSelectedTable] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    setPreview(null);
    setPreviewError(null);
    apiClient
      .getDatasetDetail(kind, id)
      .then((res) => {
        if (!active) return;
        setDetail(res);
        setSelectedTable(res.previewable_tables[0] || "");
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Could not load dataset detail.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [kind, id]);

  function loadPreview(ref: string) {
    if (!ref.includes(".")) return;
    const [schema, table] = ref.split(".", 2);
    setSelectedTable(ref);
    setPreviewing(true);
    setPreviewError(null);
    apiClient
      .previewTable(schema, table, settings.previewLimit)
      .then(setPreview)
      .catch((err) => {
        setPreview(null);
        setPreviewError(err instanceof Error ? err.message : "Preview failed.");
      })
      .finally(() => setPreviewing(false));
  }

  function downloadPreviewCsv() {
    if (!preview || !preview.rows.length) return;
    const rows = preview.rows.map((row) =>
      Object.fromEntries(preview.columns.map((col, idx) => [col.name, row[idx]]))
    );
    saveCsv(`${preview.schema}_${preview.table}_sample`, rows);
  }

  return (
    <div className="space-y-6">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-sm text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
      >
        <ArrowLeft className="h-4 w-4" /> Back to Dataset Browser
      </button>

      {loading && (
        <div className="flex items-center gap-2 text-sm text-[var(--ink-muted)]">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading dataset metadata...
        </div>
      )}
      {error && <div className="rounded-lg border border-[var(--oppose)] bg-[var(--surface)] p-4 text-sm">{error}</div>}

      {detail && (
        <>
          <header className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono-id text-xs text-[var(--ink-muted)]">
                {detail.kind}:{detail.id}
              </span>
              <StatusBadge status={detail.status} label={detail.status_label} />
            </div>
            <h1 className="font-editorial text-3xl font-bold">{detail.title}</h1>
            {detail.summary && <p className="max-w-3xl text-sm text-[var(--ink-muted)]">{detail.summary}</p>}
          </header>

          {/* Key Metadata */}
          <section className={`${CARD} grid gap-4 sm:grid-cols-2 lg:grid-cols-4`}>
            <div>
              <div className={LABEL}>Publisher / Group</div>
              <div className="mt-1 text-sm">{detail.publisher || detail.source_group}</div>
            </div>
            <div>
              <div className={LABEL}>Updated / Years</div>
              <div className="mt-1 text-sm">{detail.modified || detail.years || "Not stated"}</div>
            </div>
            <div>
              <div className={LABEL}>Formats</div>
              <div className="mt-1 text-sm">{detail.formats.length ? detail.formats.join(", ") : "Not stated"}</div>
            </div>
            <div>
              <div className={LABEL}>Licence / Access</div>
              <div className="mt-1 text-sm">{detail.licence || detail.access || "Not stated"}</div>
            </div>
          </section>

          {detail.join_keys.length > 0 && (
            <section className={CARD}>
              <div className={LABEL}>Detected Join Keys</div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {detail.join_keys.map((k) => (
                  <span
                    key={k}
                    className="rounded border border-[var(--border)] bg-[var(--surface-elevated)] px-2 py-0.5 font-mono-id text-xs"
                  >
                    {k}
                  </span>
                ))}
              </div>
            </section>
          )}

          {/* Live Load State */}
          {detail.load_state && (
            <section className={`${CARD} space-y-2`}>
              <div className={LABEL}>Warehouse Load Status</div>
              <div className="text-sm">
                Last status: <strong>{detail.load_state.last_status || "unknown"}</strong> ·{" "}
                {detail.load_state.run_count} recorded runs
                {detail.load_state.loaded_at ? ` · last loaded ${detail.load_state.loaded_at.slice(0, 10)}` : ""}
              </div>
              {detail.load_state.checks.length > 0 && (
                <div className="flex flex-wrap gap-2 pt-1">
                  {detail.load_state.checks.map((c) => (
                    <span
                      key={c.check_id}
                      className={`rounded border px-2 py-0.5 text-xs ${
                        c.status === "pass"
                          ? "border-emerald-500/40 text-emerald-300"
                          : "border-amber-500/40 text-amber-300"
                      }`}
                    >
                      {c.check_id}: {c.status}
                    </span>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* Safe Data Preview */}
          {detail.previewable_tables.length > 0 && (
            <section className={`${CARD} space-y-3`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className={LABEL}>Data Preview (Read-Only, Allowlisted Tables)</div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Table to preview"
                    value={selectedTable}
                    onChange={(e) => setSelectedTable(e.target.value)}
                    className={CONTROL}
                  >
                    {detail.previewable_tables.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => loadPreview(selectedTable)}
                    disabled={previewing}
                    className={`${CONTROL} inline-flex items-center gap-1.5 border-[var(--accent)] text-[var(--accent)] cursor-pointer disabled:opacity-50`}
                  >
                    {previewing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Eye className="h-3.5 w-3.5" />}
                    Load {settings.previewLimit} rows
                  </button>
                  {preview && preview.rows.length > 0 && (
                    <button
                      type="button"
                      onClick={downloadPreviewCsv}
                      className={`${CONTROL} inline-flex items-center gap-1.5 cursor-pointer`}
                    >
                      <Download className="h-3.5 w-3.5" /> CSV
                    </button>
                  )}
                </div>
              </div>

              {previewError && <div className="text-sm text-rose-300">{previewError}</div>}

              {preview && (
                <div className="space-y-2">
                  <div className="text-xs text-[var(--ink-muted)]">
                    Showing {preview.rows.length} rows of{" "}
                    <span className="font-mono-id">
                      {preview.schema}.{preview.table}
                    </span>
                    {preview.row_estimate !== null ? ` (~${fmtNum(preview.row_estimate)} estimated total)` : ""}.
                  </div>
                  <div className="overflow-x-auto rounded border border-[var(--border)]">
                    <table className="w-full border-collapse text-left text-xs">
                      <thead className="bg-[var(--surface-elevated)]">
                        <tr>
                          {preview.columns.map((col) => (
                            <th key={col.name} className="whitespace-nowrap border-b border-[var(--border)] px-3 py-2">
                              <div className="font-mono-id text-[var(--ink)]">{col.name}</div>
                              <div className="font-normal text-[10px] text-[var(--ink-muted)]">{col.type}</div>
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {preview.rows.map((row, rIdx) => (
                          <tr key={rIdx} className="border-b border-[var(--border)]/60 last:border-0">
                            {row.map((val, cIdx) => (
                              <td
                                key={cIdx}
                                className="max-w-[260px] truncate px-3 py-1.5 font-mono-id text-[var(--ink-muted)]"
                                title={val === null || val === undefined ? "" : String(val)}
                              >
                                {val === null || val === undefined ? "—" : typeof val === "object" ? JSON.stringify(val) : String(val)}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </section>
          )}

          {/* Fields */}
          {detail.fields.length > 0 && (
            <section className={`${CARD} space-y-2`}>
              <div className={LABEL}>Field Inventory ({detail.fields.length})</div>
              <div className="max-h-96 overflow-y-auto rounded border border-[var(--border)]">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-[var(--surface-elevated)]">
                    <tr>
                      <th className="border-b border-[var(--border)] px-3 py-2">Field</th>
                      <th className="border-b border-[var(--border)] px-3 py-2">Status</th>
                      <th className="border-b border-[var(--border)] px-3 py-2">Tables</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.fields.map((f) => (
                      <tr key={`${f.name}:${f.status}`} className="border-b border-[var(--border)]/50 last:border-0">
                        <td className="px-3 py-1.5 font-mono-id">{f.name}</td>
                        <td className="px-3 py-1.5 text-[var(--ink-muted)]">{f.status}</td>
                        <td className="px-3 py-1.5 font-mono-id text-[var(--ink-muted)]">{f.tables.join(", ") || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* Publisher Links */}
          {(detail.url || detail.file_urls.length > 0) && (
            <section className={`${CARD} space-y-2`}>
              <div className={LABEL}>Publisher Sources</div>
              <ul className="space-y-1 text-xs">
                {detail.url && (
                  <li className="break-all">
                    <a href={detail.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[var(--link)] hover:underline">
                      {detail.url} <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  </li>
                )}
                {detail.file_urls
                  .filter((u) => u !== detail.url)
                  .slice(0, 12)
                  .map((u) => (
                    <li key={u} className="break-all">
                      <a href={u} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[var(--link)] hover:underline">
                        {u} <ExternalLink className="h-3 w-3 shrink-0" />
                      </a>
                    </li>
                  ))}
              </ul>
            </section>
          )}

          {/* Collapsible Raw Metadata */}
          {detail.raw_metadata && (
            <details className={CARD}>
              <summary className={`${LABEL} cursor-pointer`}>Raw Publisher Record (JSON)</summary>
              <pre className="mt-3 max-h-96 overflow-auto rounded bg-[var(--bg)] p-3 font-mono-id text-[11px] text-[var(--ink-muted)]">
                {JSON.stringify(detail.raw_metadata, null, 2)}
              </pre>
            </details>
          )}
        </>
      )}
    </div>
  );
}

/** Lightweight settings drawer stub (Phase 4 expands this with citation, AI, and saved-view configs). */
export function SettingsDrawer({
  open,
  settings,
  onChange,
  onClose,
  onNavigate,
}: {
  open: boolean;
  settings: BrowserSettings;
  onChange: (next: BrowserSettings) => void;
  onClose: () => void;
  onNavigate?: (path: string) => void;
}) {
  if (!open) return null;

  function pinCurrentView() {
    const path = window.location.pathname + window.location.search;
    if (settings.savedViews.some((v) => v.path === path)) return;
    const label = path === "/" ? "Home Search" : path.slice(1).replace(/\//g, " / ").slice(0, 40);
    onChange({ ...settings, savedViews: [...settings.savedViews, { label, path }] });
  }

  return (
    <div className="no-print fixed inset-0 z-40 flex justify-end bg-black/50" onClick={onClose}>
      <aside
        className="flex h-full w-full max-w-sm flex-col gap-5 border-l border-[var(--border)] bg-[var(--bg)] p-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[var(--border)] pb-3">
          <div className="inline-flex items-center gap-2 font-semibold">
            <Settings className="h-4 w-4 text-[var(--accent)]" /> Browser Settings
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="rounded p-1 text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <label className="space-y-1.5 text-sm">
          <span className={LABEL}>Datasets per page</span>
          <select
            value={settings.pageSize}
            onChange={(e) => onChange({ ...settings, pageSize: Number(e.target.value) })}
            className={`${CONTROL} w-full`}
          >
            {[15, 30, 50, 100].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>

        <label className="space-y-1.5 text-sm">
          <span className={LABEL}>Table preview row limit</span>
          <select
            value={settings.previewLimit}
            onChange={(e) => onChange({ ...settings, previewLimit: Number(e.target.value) })}
            className={`${CONTROL} w-full`}
          >
            {[10, 25, 50, 100].map((n) => (
              <option key={n} value={n}>
                {n} rows
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center justify-between gap-3 text-sm cursor-pointer">
          <span>
            <span className={LABEL}>Highlight legal citations</span>
            <span className="block text-xs text-[var(--ink-muted)]">Show Wikipedia-style links & tooltips in bill text</span>
          </span>
          <input
            type="checkbox"
            checked={settings.highlightCitations}
            onChange={(e) => onChange({ ...settings, highlightCitations: e.target.checked })}
            className="h-4 w-4 accent-[var(--accent)]"
          />
        </label>

        <div className="space-y-2 border-t border-[var(--border)] pt-4">
          <div className="flex items-center justify-between">
            <span className={LABEL}>Saved Views ({settings.savedViews.length})</span>
            <button
              type="button"
              onClick={pinCurrentView}
              className="rounded border border-[var(--border)] px-2 py-0.5 text-[11px] text-[var(--accent)] hover:border-[var(--accent)] cursor-pointer"
            >
              + Pin current page
            </button>
          </div>
          {settings.savedViews.length === 0 ? (
            <p className="text-xs text-[var(--ink-muted)]">No pinned views yet. Pin any dataset, dossier, or ops page for one-click access.</p>
          ) : (
            <ul className="space-y-1.5">
              {settings.savedViews.map((v) => (
                <li key={v.path} className="flex items-center justify-between gap-2 rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      onNavigate?.(v.path);
                      onClose();
                    }}
                    className="truncate text-left text-[var(--link)] hover:underline cursor-pointer"
                  >
                    {v.label}
                  </button>
                  <button
                    type="button"
                    aria-label={`Remove ${v.label}`}
                    onClick={() => onChange({ ...settings, savedViews: settings.savedViews.filter((item) => item.path !== v.path) })}
                    className="text-[var(--ink-muted)] hover:text-rose-300 cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <p className="mt-auto text-xs text-[var(--ink-muted)]">
          Saved locally in your browser. All settings apply immediately without restarting the server.
        </p>
      </aside>
    </div>
  );
}
