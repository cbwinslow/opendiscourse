import { useEffect, useState } from "react";
import { Activity, AlertTriangle, ArrowLeft, CheckCircle2, Clock, Loader2, RefreshCw } from "lucide-react";
import { apiClient, fmtNum, type OpsCommandSpans, type OpsOverview } from "../api";

const CARD = "rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4";
const LABEL = "text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]";

function fmtSeconds(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value >= 60) return `${(value / 60).toFixed(1)}m`;
  return `${value.toFixed(2)}s`;
}

function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" });
}

/** Read-only Ops & Telemetry dashboard over `ingest.command_run`, `ingest.span`, and `ingest.data_check`. */
export function OpsPage({ onBack }: { onBack: () => void }) {
  const [data, setData] = useState<OpsOverview | null>(null);
  const [errorsOnly, setErrorsOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<OpsCommandSpans | null>(null);
  const [loadingSpans, setLoadingSpans] = useState(false);

  function refresh() {
    setLoading(true);
    setError(null);
    apiClient
      .getOpsOverview(40, errorsOnly)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load telemetry."))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    refresh();
  }, [errorsOnly]);

  function openSpans(commandId: string) {
    setLoadingSpans(true);
    apiClient
      .getCommandSpans(commandId)
      .then(setSelected)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load spans."))
      .finally(() => setLoadingSpans(false));
  }

  const maxSpanSec = Math.max(
    0.001,
    ...(selected?.spans || []).map((s) => Number(s.seconds) || 0)
  );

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
        <button
          type="button"
          onClick={refresh}
          className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      <header>
        <h1 className="font-editorial text-3xl font-bold">Ops & Telemetry</h1>
        <p className="mt-1 text-sm text-[var(--ink-muted)]">
          Read-only view of recorded CLI runs, nested timing spans (OpenTelemetry-compatible), error logs, and failing data checks.
        </p>
      </header>

      {data?.warnings && data.warnings.length > 0 && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
          {data.warnings.map((w) => (
            <div key={w}>{w}</div>
          ))}
        </div>
      )}

      {error && <div className="rounded-lg border border-[var(--oppose)] bg-[var(--surface)] p-4 text-sm">{error}</div>}

      {data && (
        <>
          <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className={CARD}>
              <div className={`${LABEL} inline-flex items-center gap-1`}>
                <Activity className="h-3.5 w-3.5 text-[var(--accent)]" /> Commands (7d)
              </div>
              <div className="font-mono-id mt-1 text-2xl font-bold">{fmtNum(data.summary.commands_7d)}</div>
            </div>
            <div className={CARD}>
              <div className={`${LABEL} inline-flex items-center gap-1`}>
                <AlertTriangle className="h-3.5 w-3.5 text-rose-400" /> Failed Commands (7d)
              </div>
              <div className="font-mono-id mt-1 text-2xl font-bold">{fmtNum(data.summary.failed_commands_7d)}</div>
            </div>
            <div className={CARD}>
              <div className={`${LABEL} inline-flex items-center gap-1`}>
                <Clock className="h-3.5 w-3.5 text-amber-400" /> Error Spans (7d)
              </div>
              <div className="font-mono-id mt-1 text-2xl font-bold">{fmtNum(data.summary.error_spans_7d)}</div>
            </div>
            <div className={CARD}>
              <div className={`${LABEL} inline-flex items-center gap-1`}>
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Failing Data Checks
              </div>
              <div className="font-mono-id mt-1 text-2xl font-bold">{fmtNum(data.summary.failing_checks)}</div>
            </div>
          </section>

          {/* Span Waterfall Drawer/Card */}
          {(loadingSpans || selected) && (
            <section className={`${CARD} space-y-3 border-[var(--accent)]/60`}>
              <div className="flex items-center justify-between gap-2">
                <div className={LABEL}>
                  Span Waterfall {selected ? `· ${selected.command.command}` : ""}
                </div>
                {selected && (
                  <button
                    type="button"
                    onClick={() => setSelected(null)}
                    className="text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
                  >
                    Close
                  </button>
                )}
              </div>
              {loadingSpans && (
                <div className="flex items-center gap-2 text-xs text-[var(--ink-muted)]">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading spans...
                </div>
              )}
              {selected && !loadingSpans && (
                <div className="space-y-1.5">
                  {selected.command.error && (
                    <pre className="overflow-x-auto rounded bg-rose-950/40 p-2 text-[11px] text-rose-200">
                      {selected.command.error}
                    </pre>
                  )}
                  {selected.spans.length === 0 ? (
                    <div className="text-xs text-[var(--ink-muted)]">No nested spans recorded for this command.</div>
                  ) : (
                    selected.spans.map((s) => {
                      const pct = Math.max(2, ((Number(s.seconds) || 0) / maxSpanSec) * 100);
                      return (
                        <div key={s.span_id} className="grid grid-cols-[180px_1fr_70px] items-center gap-2 text-xs">
                          <span className="truncate font-mono-id text-[var(--ink-muted)]" title={`${s.kind}:${s.name}`}>
                            {s.kind}:{s.name}
                          </span>
                          <div className="h-3 overflow-hidden rounded bg-[var(--surface-elevated)]">
                            <div
                              className={`h-full rounded ${s.status === "error" ? "bg-rose-500" : "bg-[var(--accent)]"}`}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <span className="text-right font-mono-id text-[var(--ink)]">{fmtSeconds(Number(s.seconds))}</span>
                        </div>
                      );
                    })
                  )}
                </div>
              )}
            </section>
          )}

          {/* Command Runs */}
          <section className={`${CARD} space-y-3`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className={LABEL}>Recent Command Runs</div>
              <label className="inline-flex items-center gap-1.5 text-xs text-[var(--ink-muted)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={errorsOnly}
                  onChange={(e) => setErrorsOnly(e.target.checked)}
                  className="accent-[var(--accent)]"
                />
                Errors only
              </label>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="border-b border-[var(--border)] text-[var(--ink-muted)]">
                  <tr>
                    <th className="py-2 pr-3">Started</th>
                    <th className="py-2 pr-3">Command</th>
                    <th className="py-2 pr-3">Duration</th>
                    <th className="py-2 pr-3">Exit</th>
                    <th className="py-2">Error / Action</th>
                  </tr>
                </thead>
                <tbody>
                  {data.commands.map((c) => (
                    <tr key={c.command_id} className="border-b border-[var(--border)]/50 last:border-0">
                      <td className="whitespace-nowrap py-2 pr-3 font-mono-id text-[var(--ink-muted)]">{fmtTime(c.started_at)}</td>
                      <td className="py-2 pr-3 font-mono-id font-medium">{c.command}</td>
                      <td className="py-2 pr-3 font-mono-id text-[var(--ink-muted)]">{fmtSeconds(Number(c.seconds))}</td>
                      <td className="py-2 pr-3">
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                            c.exit_code === 0
                              ? "border-emerald-500/40 text-emerald-300"
                              : "border-rose-500/40 text-rose-300"
                          }`}
                        >
                          {c.exit_code}
                        </span>
                      </td>
                      <td className="py-2">
                        <button
                          type="button"
                          onClick={() => openSpans(c.command_id)}
                          className="text-[var(--link)] hover:underline cursor-pointer"
                        >
                          Inspect spans
                        </button>
                        {c.error && <span className="ml-2 text-rose-300">{c.error.slice(0, 80)}</span>}
                      </td>
                    </tr>
                  ))}
                  {data.commands.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-4 text-center text-[var(--ink-muted)]">
                        No command runs recorded matching this filter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Slowest Spans */}
          {data.slow_spans.length > 0 && (
            <section className={`${CARD} space-y-2`}>
              <div className={LABEL}>Slowest Spans (7d)</div>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="border-b border-[var(--border)] text-[var(--ink-muted)]">
                    <tr>
                      <th className="py-2 pr-3">Kind</th>
                      <th className="py-2 pr-3">Name</th>
                      <th className="py-2 pr-3">Duration</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.slow_spans.map((s) => (
                      <tr key={s.span_id} className="border-b border-[var(--border)]/50 last:border-0">
                        <td className="py-1.5 pr-3 font-mono-id text-[var(--ink-muted)]">{s.kind}</td>
                        <td className="py-1.5 pr-3 font-mono-id">{s.name}</td>
                        <td className="py-1.5 pr-3 font-mono-id">{fmtSeconds(Number(s.seconds))}</td>
                        <td className="py-1.5">{s.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
