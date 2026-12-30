import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDownUp, Download, ExternalLink } from "lucide-react";
import { apiClient, fmtNum, saveCsv, type AmendmentWords, type BillTimelineSteps, type TimelineStep } from "../api";

/** Kind of step, its name on the filter, and its name beside one step. */
const KINDS: Array<[string, string, string]> = [
  ["action", "Actions", "Action"],
  ["vote", "Votes", "Vote"],
  ["amendment_submitted", "Amendments offered", "Offered"],
  ["amendment_action", "Amendment actions", "Amendment"],
  ["text", "Texts", "Text"],
  ["summary", "Summaries", "Summary"],
  ["cost_estimate", "Cost estimates", "Cost estimate"],
];
const AMENDMENT_KINDS = ["amendment_submitted", "amendment_action"];
/** Above this many amendment steps, they start hidden so the bill's own steps can be read. */
const MANY_AMENDMENTS = 40;
const AMENDMENT_NAMES: Record<string, string> = { HAMDT: "H.Amdt.", SAMDT: "S.Amdt.", SUAMDT: "S.Up.Amdt." };

function amendmentName(step: TimelineStep): string | null {
  if (!step.amendment_number) return null;
  return step.amendment_type ? `${AMENDMENT_NAMES[step.amendment_type] ?? step.amendment_type} ${step.amendment_number}` : step.amendment_number;
}

function voteColour(result: string | null): string {
  if (/fail|reject|not agreed|not sustained|not invoked/i.test(result ?? "")) return "text-[var(--oppose)]";
  return /pass|agreed|confirm|invoked|sustained|adopted/i.test(result ?? "") ? "text-[var(--support)]" : "text-[var(--ink)]";
}

function washingtonTime(at: string): string {
  return new Date(at).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });
}

/** Congress.gov links Senate amendments to the page that prints them since the 104th Congress. */
const WORDS_FROM = 104;

/** The words of one Senate amendment, asked for only when a reader opens them: some fill hundreds of pages. */
function Words({ congress, number }: { congress: string; number: string }) {
  const [open, setOpen] = useState(false);
  const [found, setFound] = useState<AmendmentWords | null>(null);
  const [error, setError] = useState<string | null>(null);
  const asking = useRef(false);
  const toggle = () => {
    setOpen(!open);
    if (open || found || asking.current) return;
    asking.current = true;
    setError(null);
    apiClient
      .getAmendmentWords(congress, number)
      .then(setFound)
      .catch((err) => setError(err instanceof Error ? err.message : "The words could not be loaded"))
      .finally(() => {
        asking.current = false;
      });
  };
  return (
    <div className="mt-1">
      <button type="button" aria-expanded={open} onClick={toggle} className="no-print text-[var(--link)] hover:underline cursor-pointer">
        {open ? "Hide the words" : "Show the words"}
      </button>
      {open && error && <p className="text-[var(--oppose)]">{error}</p>}
      {open && !error && !found && <p className="text-[var(--ink-muted)]">Loading the words...</p>}
      {open && found?.status === "not_loaded" && <p className="text-[var(--ink-muted)]">The words of this amendment are not in the database.</p>}
      {open && found?.status === "not_found" && (
        <p className="text-[var(--ink-muted)]">No words are held: the Congressional Record of the day Congress.gov names does not show them, or that issue was not available.</p>
      )}
      {open &&
        found?.versions.map((version) => (
          <div key={version.entry} className="mt-2 space-y-1">
            {found.versions.length > 1 && <p className="font-semibold">Printed version {version.entry} of {found.versions.length}</p>}
            {version.words !== null && (
              <pre className="max-h-96 overflow-auto print:max-h-none print:overflow-visible whitespace-pre-wrap rounded-md border border-[var(--border)] bg-[var(--surface-elevated)] p-3 text-[11px] leading-5">{version.words}</pre>
            )}
            {version.notes.map((note) => (
              <p key={note} className="text-[var(--ink-muted)]">{note}</p>
            ))}
            {version.url && (
              <a href={version.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[var(--link)] hover:underline">
                Congressional Record <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        ))}
    </div>
  );
}

function Step({ step, congress }: { step: TimelineStep; congress?: string }) {
  const amendment = amendmentName(step);
  const hasWords = step.kind === "amendment_submitted" && step.amendment_type === "SAMDT" && step.amendment_number && Number(congress) >= WORDS_FROM;
  return (
    <li className="flex gap-3 px-4 py-2 text-xs">
      <span className="w-24 shrink-0 text-[10px] uppercase leading-4 tracking-wide text-[var(--ink-muted)]">
        {KINDS.find(([kind]) => kind === step.kind)?.[2] ?? step.kind}
      </span>
      <div className="min-w-0 flex-1">
        <div className="break-words">
          {amendment && <span className="font-mono-id mr-1.5 font-semibold text-[var(--accent)]">{amendment}</span>}
          {step.description || "No description published"}
        </div>
        {step.kind === "vote" && (
          <div className="font-mono-id mt-0.5">
            <span className={voteColour(step.result)}>{step.result || "Recorded"}</span>
            {step.yea_total !== null && step.nay_total !== null && ` · ${fmtNum(step.yea_total)} yes, ${fmtNum(step.nay_total)} no`}
            {step.chamber && <span className="text-[var(--ink-muted)]"> · {step.chamber}</span>}
          </div>
        )}
        {hasWords && <Words congress={congress!} number={step.amendment_number!} />}
      </div>
      {step.occurred_at && <span className="font-mono-id shrink-0 text-[var(--ink-muted)]">{washingtonTime(step.occurred_at)}</span>}
      {step.url && (
        <a href={step.url} target="_blank" rel="noreferrer" className="inline-flex shrink-0 items-center gap-1 text-[var(--link)] hover:underline">
          Open <ExternalLink className="h-3 w-3" />
        </a>
      )}
    </li>
  );
}

/** Everything that happened to one bill, by day, with a switch for each kind of step. */
export function BillTimeline({ billId, name, congress }: { billId: string; name: string; congress?: string }) {
  const [data, setData] = useState<BillTimelineSteps | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [newestFirst, setNewestFirst] = useState(false);

  useEffect(() => {
    let current = true;
    setData(null);
    setError(null);
    apiClient
      .getBillTimeline(billId)
      .then((found) => {
        if (!current) return;
        const amendments = found.steps.filter((s) => AMENDMENT_KINDS.includes(s.kind)).length;
        setHidden(new Set(amendments > MANY_AMENDMENTS ? AMENDMENT_KINDS : []));
        setData(found);
      })
      .catch((err) => current && setError(err instanceof Error ? err.message : "Failed to load the timeline"));
    return () => {
      current = false;
    };
  }, [billId]);

  const counts = useMemo(() => {
    const found: Record<string, number> = {};
    for (const step of data?.steps ?? []) found[step.kind] = (found[step.kind] ?? 0) + 1;
    return found;
  }, [data]);

  // a step keeps its key when others are hidden or the order turns, so opened words stay open
  const place = useMemo(() => new Map((data?.steps ?? []).map((step, index) => [step, index])), [data]);

  const shown = useMemo(() => (data?.steps ?? []).filter((s) => !hidden.has(s.kind)), [data, hidden]);

  const days = useMemo(() => {
    const groups: Array<[string | null, TimelineStep[]]> = [];
    for (const step of shown) {
      const last = groups[groups.length - 1];
      if (last && last[0] === step.occurred_on) last[1].push(step);
      else groups.push([step.occurred_on, [step]]);
    }
    if (!newestFirst) return groups;
    const dated = groups.filter(([day]) => day !== null).reverse();
    return [...dated.map(([day, steps]): [string | null, TimelineStep[]] => [day, [...steps].reverse()]), ...groups.filter(([day]) => day === null)];
  }, [shown, newestFirst]);

  if (error) return <p className="text-sm text-[var(--oppose)]">{error}</p>;
  if (!data) return <p className="py-6 text-center text-sm text-[var(--ink-muted)]">Loading timeline...</p>;
  if (data.steps.length === 0) return <p className="text-sm text-[var(--ink-muted)]">No dated steps are held for this bill.</p>;

  const toggle = (kind: string) =>
    setHidden((before) => {
      const after = new Set(before);
      if (!after.delete(kind)) after.add(kind);
      return after;
    });

  return (
    <section className="space-y-4">
      <div className="no-print flex flex-wrap items-center gap-2">
        {KINDS.filter(([kind]) => counts[kind]).map(([kind, label]) => (
          <button
            key={kind}
            type="button"
            aria-pressed={!hidden.has(kind)}
            onClick={() => toggle(kind)}
            className={`rounded-full border px-3 py-1 text-xs cursor-pointer ${
              hidden.has(kind) ? "border-[var(--border)] text-[var(--ink-muted)] line-through" : "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
            }`}
          >
            {label} ({fmtNum(counts[kind])})
          </button>
        ))}
        <button
          type="button"
          onClick={() => setNewestFirst(!newestFirst)}
          className="ml-auto inline-flex items-center gap-1.5 text-xs text-[var(--link)] hover:underline cursor-pointer"
        >
          <ArrowDownUp className="h-3.5 w-3.5" /> {newestFirst ? "Newest first" : "Oldest first"}
        </button>
        <button
          type="button"
          disabled={shown.length === 0}
          onClick={() => saveCsv(`timeline-${name}`, shown as unknown as Array<Record<string, unknown>>)}
          className="inline-flex items-center gap-1.5 text-xs text-[var(--link)] hover:underline cursor-pointer disabled:opacity-50"
        >
          <Download className="h-3.5 w-3.5" /> CSV
        </button>
      </div>
      <p className="text-xs text-[var(--ink-muted)]">
        Showing {fmtNum(shown.length)} of {fmtNum(data.steps.length)} steps
        {hidden.size > 0 && ". Crossed-out kinds are hidden; click one to show it"}
        {data.more && ". This bill has more steps than can be shown here"}.
      </p>

      <ol className="space-y-3">
        {days.map(([day, steps]) => (
          <li key={day ?? "undated"} className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
            <h3 className="font-mono-id border-b border-[var(--border)] bg-[var(--surface-elevated)] px-4 py-1.5 text-xs font-semibold">
              {day ?? "No date published"}
            </h3>
            <ul className="divide-y divide-[var(--border)]">
              {steps.map((step) => (
                <Step key={place.get(step)} step={step} congress={congress} />
              ))}
            </ul>
          </li>
        ))}
      </ol>
      <p className="text-xs text-[var(--ink-muted)]">{data.notes.join(" ")} Times are Washington time.</p>
    </section>
  );
}
