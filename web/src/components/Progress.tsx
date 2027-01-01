import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { apiClient, type LoadingProgress } from "../api";

const CARD = "rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4";
const TITLE = "text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]";
const MUTED = "text-sm text-[var(--ink-muted)]";
const STATES: Record<LoadingProgress["sources"][number]["state"], string> = {
  failed: "The last load failed",
  problems: "Checks found problems",
  could_not_run: "A check could not run",
  changed: "Loaded again since its checks",
  unchecked: "No check has run",
  passed: "Its checks passed",
};
const ORDER = Object.keys(STATES);

function when(moment: string | null): string {
  return moment ? new Date(moment).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "never";
}

function outcome(code: number): string {
  return code === 0 ? "done" : code === 2 ? "ended with gaps" : "failed";
}

/** Which loads run, how far sources that arrive in parts are, and what the last checks said. Reads again every minute. */
export function ProgressPage({ onBack }: { onBack: () => void }) {
  const [data, setData] = useState<LoadingProgress | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [readAt, setReadAt] = useState("");

  useEffect(() => {
    let open = true;
    const read = () =>
      apiClient
        .getProgress()
        .then((found) => {
          if (!open) return;
          setData(found);
          setError(null);
          setReadAt(new Date().toLocaleTimeString());
        })
        .catch((err) => open && setError(err instanceof Error ? err.message : "The request failed"));
    read();
    const timer = window.setInterval(read, 60000);
    return () => {
      open = false;
      window.clearInterval(timer);
    };
  }, []);

  const sources = [...(data?.sources || [])].sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state));
  return (
    <div className="space-y-8">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 text-sm text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer">
        <ArrowLeft className="h-4 w-4" /> Back to search
      </button>
      <header>
        <h1 className="font-editorial text-3xl font-bold">What is loaded</h1>
        <p className={`mt-2 ${MUTED}`}>{readAt ? `Read at ${readAt}. This page reads again every minute.` : "Reading..."}</p>
      </header>
      {error && <div className="rounded-lg border border-[var(--oppose)] bg-[var(--surface)] p-4 text-sm">{error}{data && " The figures below are older."}</div>}
      {data && (
        <>
          <section className="space-y-2">
            <h2 className={TITLE}>Loading now</h2>
            {data.running.length === 0 && <p className={MUTED}>No load is writing at this moment. One may be waiting for its turn.</p>}
            {data.running.map((r) => (
              <div key={`${r.dataset_id}|${r.started_at}`} className={CARD}>
                <span className="font-medium">{r.title}</span> <span className={MUTED}>since {when(r.started_at)}{r.long && ". More than a day: it may still run, or it was cut off without a word."}</span>
              </div>
            ))}
          </section>

          {(data.parts.length > 0 || data.parts_unread.length > 0) && (
            <section className="space-y-2">
              <h2 className={TITLE}>Sources that arrive in parts</h2>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {data.parts.map((p) => (
                  <div key={p.title} className={CARD}>
                    <div className="flex justify-between gap-3 text-sm">
                      <span className="font-medium">{p.title}</span>
                      <span className="shrink-0 text-[var(--ink-muted)]">{p.held} of {p.published} {p.unit}</span>
                    </div>
                    <progress className="mt-2 h-2 w-full" value={p.held} max={p.published} aria-label={p.title} />
                  </div>
                ))}
              </div>
              {data.parts_unread.length > 0 && <p className={MUTED}>Could not be counted now: {data.parts_unread.join(", ")}</p>}
            </section>
          )}

          <section className="space-y-2">
            <h2 className={TITLE}>Sources ({sources.length})</h2>
            <p className={MUTED}>A check only finds what it was written to find, so "passed" does not prove that a source is complete.</p>
            {sources.map((s) => (
              <div key={s.dataset_id} className={CARD}>
                <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
                  <span className="font-medium">{s.title}</span>
                  <span className="text-sm">{STATES[s.state]}{s.checks > 0 && ` (${s.passed} of ${s.checks} passed)`}</span>
                </div>
                <div className="mt-1 text-xs text-[var(--ink-muted)]">
                  Last finished load: {s.loaded_at ? when(s.loaded_at) : "not recorded"}{s.checked_at && ` · oldest check: ${when(s.checked_at)}`}
                </div>
                {s.failing.map((f) => (
                  <details key={f.check_id} className="mt-2 text-sm">
                    <summary className="cursor-pointer">{f.status === "could_not_run" ? "Could not run" : `${f.problem_count.toLocaleString()} found`}: {f.title}</summary>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-[var(--ink-muted)]">
                      {f.problems.map((text) => <li key={text} className="break-words">{text}</li>)}
                      {f.problem_count > f.problems.length && <li>and {(f.problem_count - f.problems.length).toLocaleString()} more</li>}
                    </ul>
                  </details>
                ))}
              </div>
            ))}
          </section>

          <section className="space-y-2">
            <h2 className={TITLE}>Loads of the last 24 hours</h2>
            {data.recent.length === 0 && <p className={MUTED}>None.</p>}
            {data.recent.length === 50 && <p className={MUTED}>The newest 50.</p>}
            <ul className="space-y-1 text-sm">
              {data.recent.map((r, i) => (
                <li key={`${r.line}|${r.finished_at}|${i}`}>
                  <span className="font-mono-id text-xs">{r.line}</span> <span className="text-[var(--ink-muted)]">{outcome(r.exit_code)} {when(r.finished_at)}, {Math.max(1, Math.round(r.seconds / 60))} min</span>
                  {r.error && <div className="text-xs text-[var(--oppose)]">{r.error.slice(0, 300)}</div>}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
