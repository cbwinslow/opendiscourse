import { ExternalLink } from "lucide-react";
import { fmtNum, saveCsv } from "../api";

interface Lobbyist {
  organization_id: string;
  name: string | null;
  reports: number;
  first_year: number;
  last_year: number;
}

interface Report {
  filing_uuid: string;
  filing_year: number;
  posted_on: string | null;
  issue_code: string | null;
  raw_bill_citation: string;
  canonical_url: string | null;
  client_name: string | null;
  registrant_name: string | null;
}

export interface Lobbying {
  totals: {
    reports: number;
    clients: number;
    firms: number;
    first_posted: string | null;
    last_posted: string | null;
    doubtful_reports: number;
    earlier_law_congress: number | null;
  };
  top_clients: Lobbyist[];
  top_firms: Lobbyist[];
  notes: string[];
}

const card = "rounded-lg border border-[var(--border)] bg-[var(--surface)] overflow-hidden";
const SAFE_URL = /^https:\/\//;

function ordinal(n: number): string {
  const tens = n % 100;
  return `${n}${tens > 10 && tens < 14 ? "th" : (["th", "st", "nd", "rd"][n % 10] ?? "th")}`;
}

function Ranking({ title, total, rows, file }: { title: string; total: number; rows: Lobbyist[]; file: string }) {
  return (
    <section className={card}>
      <div className="flex items-center justify-between gap-3 border-b border-[var(--border)] px-4 py-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
          {title} ({fmtNum(total)}){total > rows.length ? `, the ${rows.length} with the most reports` : ""}
        </h2>
        <button
          type="button"
          onClick={() => saveCsv(file, rows.map((r) => ({ ...r })))}
          className="no-print shrink-0 text-xs font-medium text-[var(--accent)] hover:underline cursor-pointer"
        >
          Download CSV
        </button>
      </div>
      <ul className="divide-y divide-[var(--border)] text-xs">
        {rows.map((r) => (
          <li key={r.organization_id} className="flex items-baseline justify-between gap-3 px-4 py-2">
            <span>{r.name ?? "Name not held"}</span>
            <span className="font-mono-id shrink-0 text-[var(--ink-muted)]">
              {fmtNum(r.reports)} report{r.reports === 1 ? "" : "s"}, {r.first_year === r.last_year ? r.first_year : `${r.first_year}–${r.last_year}`}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Who lobbied on a bill: the clients and firms whose reports to the Senate name it, and the newest of those reports. */
export function BillLobbying({ lobbying, reports, name }: { lobbying: Lobbying | null; reports: Report[]; name: string }) {
  if (!lobbying) {
    return <p className="text-xs text-[var(--ink-muted)]">No lobbying report we hold names this bill by its number.</p>;
  }
  const t = lobbying.totals;
  return (
    <div className="space-y-6">
      <p className="text-sm">
        {fmtNum(t.reports)} lobbying report{t.reports === 1 ? "" : "s"} for {fmtNum(t.clients)} client{t.clients === 1 ? "" : "s"} name this bill
        {t.first_posted && t.last_posted ? `, filed from ${t.first_posted} to ${t.last_posted}` : ""}.
      </p>
      {t.doubtful_reports > 0 && t.earlier_law_congress && (
        <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs">
          Read these with care. A bill with the same number became law in the {ordinal(t.earlier_law_congress)} Congress, and some of these reports may mean that law:{" "}
          {fmtNum(t.doubtful_reports)} do not say which Congress they mean.
        </p>
      )}
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Ranking title="Clients" total={t.clients} rows={lobbying.top_clients} file={`${name}-lobbying-clients`} />
        <Ranking title="Lobbying firms, and clients that filed for themselves" total={t.firms} rows={lobbying.top_firms} file={`${name}-lobbying-firms`} />
      </div>
      <section className={card}>
        <h2 className="border-b border-[var(--border)] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
          {t.reports > reports.length ? `The newest ${reports.length} reports` : "The reports"}
        </h2>
        <ul className="divide-y divide-[var(--border)] text-xs">
          {reports.map((r) => (
            <li key={r.filing_uuid} className="px-4 py-2">
              <span className="font-mono-id text-[var(--ink-muted)]">{r.posted_on ?? r.filing_year}</span> <span className="font-medium">{r.client_name ?? "Name not held"}</span>
              {r.registrant_name && r.registrant_name !== r.client_name ? `, by ${r.registrant_name}` : ""}{" "}
              {r.canonical_url && SAFE_URL.test(r.canonical_url) && (
                <a href={r.canonical_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-[var(--accent)] hover:underline">
                  Report <ExternalLink className="h-3 w-3" />
                </a>
              )}
              <span className="block text-[10px] text-[var(--ink-muted)]">
                Names “{r.raw_bill_citation}”{r.issue_code ? `, issue code ${r.issue_code}` : ""}
              </span>
            </li>
          ))}
        </ul>
      </section>
      <ul className="list-disc space-y-1 px-8 text-[11px] text-[var(--ink-muted)]">
        {lobbying.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
    </div>
  );
}
