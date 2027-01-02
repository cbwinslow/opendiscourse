import { useEffect, useState } from "react";
import { ArrowLeft, ExternalLink, Printer, ShieldCheck } from "lucide-react";
import { apiClient, fmtDate, fmtNum, fmtUsd, plainText } from "../api";
import { BillLobbying } from "./BillLobbying";
import { BillTimeline } from "./BillTimeline";
import { LawEffectsPanel } from "./LawEffects";
import { BriefPanel } from "./BriefPanel";
import { LegalText } from "./LegalText";

interface BillDossierProps {
  congress: string;
  billType: string;
  billNumber: string;
  onBack: () => void;
  onOpenPerson: (ns: string, id: string) => void;
  highlightCitations?: boolean;
}

type BillTab = "timeline" | "law" | "citations" | "clauses" | "sponsors" | "votes" | "lobbying";

export function BillDossier({
  congress,
  billType,
  billNumber,
  highlightCitations = true,
  onBack,
  onOpenPerson,
}: BillDossierProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<BillTab>("timeline");
  const [citeFilter, setCiteFilter] = useState<string>("all");

  useEffect(() => {
    setLoading(true);
    setError(null);
    apiClient
      .getBill(congress, billType, billNumber)
      .then((found) => {
        setData(found);
        setTab("timeline");
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load bill"))
      .finally(() => setLoading(false));
  }, [congress, billType, billNumber]);

  if (loading) {
    return <div className="py-16 text-center text-sm text-[var(--ink-muted)]">Loading federal bill & clause citations...</div>;
  }
  if (error || !data) {
    return (
      <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-6 text-sm">
        <p className="font-semibold text-red-300">{error || "Bill not found"}</p>
        <button type="button" onClick={onBack} className="mt-3 text-xs text-[var(--link)] hover:underline cursor-pointer">
          Return to search
        </button>
      </div>
    );
  }

  const bill = data.bill || {};
  const laws: string[] = bill.public_law_numbers || [];
  const allCitations = data.citations || [];
  const filteredCitations =
    citeFilter === "all"
      ? allCitations
      : allCitations.filter((c: any) => c.citation_type === citeFilter);

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Search
        </button>
        <div className="flex items-center gap-2">
          {bill.canonical_url && (
            <a
              href={bill.canonical_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium text-[var(--link)] hover:border-[var(--link)]"
            >
              Congress.gov <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium hover:border-[var(--ink-muted)] cursor-pointer"
          >
            <Printer className="h-3.5 w-3.5" /> Print / PDF
          </button>
        </div>
      </div>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <div className="mb-1 flex flex-wrap items-center gap-2 text-[11px] font-semibold uppercase tracking-widest text-[var(--accent)]">
              <span className="font-mono-id">
                {bill.legislative_session}th Congress · {String(bill.bill_type).toUpperCase()} {bill.bill_number}
              </span>
              {bill.is_enacted_law && (
                <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[10px] text-emerald-300">
                  Enacted Law {bill.enacted_law_number || ""}
                </span>
              )}
              <span className="inline-flex items-center gap-1 rounded bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-400">
                <ShieldCheck className="h-3 w-3" /> {bill.reliability_tier || "established"}
              </span>
            </div>
            <h1 className="font-editorial text-2xl font-bold leading-snug sm:text-3xl">
              {bill.title || "Untitled Bill"}
            </h1>
            <div className="mt-2 text-xs text-[var(--ink-muted)]">
              Introduced {fmtDate(bill.introduced_date)} · Latest action {fmtDate(bill.latest_action_date)}: {bill.latest_action || "—"}
            </div>
          </div>
          <BriefPanel
            payload={{
              kind: "bill",
              congress: Number(congress),
              bill_type: billType,
              bill_number: billNumber,
            }}
            subjectLabel={`${congress} ${billType.toUpperCase()} ${billNumber}`}
          />
        </div>

        {data.studies?.length > 0 && (
          <div className="mt-4 text-xs text-[var(--ink-muted)]">
            <span className="font-semibold text-[var(--ink)]">Studies made with this database: </span>
            {data.studies.map((s: { title: string; date: string; url: string }) => (
              <a key={s.url} href={s.url} target="_blank" rel="noreferrer" className="mr-3 text-[var(--link)] hover:underline">
                {s.title} ({fmtDate(s.date)})
              </a>
            ))}
          </div>
        )}

        {bill.plain_language_summary && (
          <div className="mt-4 rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-4 text-xs leading-relaxed text-[var(--ink-muted)]">
            <div className="mb-1 font-semibold uppercase tracking-wider text-[var(--ink)]">CRS Summary</div>
            <div className="line-clamp-6 whitespace-pre-wrap">
              <LegalText text={plainText(bill.plain_language_summary)} congress={Number(congress)} enabled={highlightCitations} />
            </div>
          </div>
        )}

        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Sponsors / Cosponsors</div>
            <div className="font-mono-id mt-1 text-lg font-bold">
              {fmtNum(bill.sponsor_count)} / {fmtNum(bill.cosponsor_count)}
            </div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Extracted Citations</div>
            <div className="font-mono-id mt-1 text-lg font-bold text-[var(--accent)]">{fmtNum(allCitations.length)}</div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">GovInfo XML Clauses</div>
            <div className="font-mono-id mt-1 text-lg font-bold">{fmtNum((data.clauses || []).length)}</div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Roll-Call Votes</div>
            <div className="font-mono-id mt-1 text-lg font-bold">{fmtNum(bill.linked_roll_call_count)}</div>
          </div>
        </div>
      </section>

      <div className="no-print flex flex-wrap gap-2 border-b border-[var(--border)] pb-2">
        {(
          [
            ["timeline", "Timeline"],
            ...(laws.length ? [["law", "What the law changed"]] : []),
            ["citations", `Citations & Appropriations (${allCitations.length})`],
            ["clauses", `Bill Clauses (${(data.clauses || []).length})`],
            ["sponsors", `Sponsors (${(data.sponsors || []).length})`],
            ["votes", `Votes (${(data.roll_calls || []).length})`],
            ["lobbying", data.lobbying_problem ? "Who lobbied" : `Who lobbied (${fmtNum(data.lobbying?.totals?.reports ?? 0)} reports)`],
          ] as Array<[BillTab, string]>
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
              tab === key
                ? "bg-[var(--accent)] text-slate-950"
                : "text-[var(--ink-muted)] hover:bg-[var(--surface-elevated)] hover:text-[var(--ink)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "timeline" && <BillTimeline billId={bill.bill_id} congress={String(bill.legislative_session)} name={`${bill.legislative_session}-${bill.bill_type}-${bill.bill_number}`} />}

      {tab === "law" && laws.map((law) => <LawEffectsPanel key={law} law={law} />)}

      {tab === "citations" && (
        <section className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {["all", "dollar_amount", "usc", "public_law"].map((kind) => (
              <button
                key={kind}
                type="button"
                onClick={() => setCiteFilter(kind)}
                className={`rounded-full border px-3 py-1 text-xs cursor-pointer ${
                  citeFilter === kind
                    ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                    : "border-[var(--border)] text-[var(--ink-muted)]"
                }`}
              >
                {kind === "all" ? "All Citations" : kind === "dollar_amount" ? "$ Appropriations" : kind.toUpperCase()}
              </button>
            ))}
          </div>
          <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
                <tr>
                  <th className="px-4 py-2">Type</th>
                  <th className="px-4 py-2">Citation</th>
                  <th className="px-4 py-2">Section</th>
                  <th className="px-4 py-2 text-right">Amount USD</th>
                  <th className="px-4 py-2">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)] font-mono-id">
                {filteredCitations.map((c: any, idx: number) => (
                  <tr key={`${c.chunk_id}-${idx}`}>
                    <td className="px-4 py-2 uppercase">{c.citation_type}</td>
                    <td className="px-4 py-2 font-semibold">{c.normalized_citation || c.raw_citation}</td>
                    <td className="px-4 py-2">{c.section_number || "—"}</td>
                    <td className="px-4 py-2 text-right text-[var(--support)]">{fmtUsd(c.amount_usd)}</td>
                    <td className="px-4 py-2">
                      {c.canonical_url && (
                        <a href={c.canonical_url} target="_blank" rel="noreferrer" className="text-[var(--link)] hover:underline">
                          GovInfo
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "clauses" && (
        <section className="space-y-3">
          {(data.clauses || []).map((cl: any) => (
            <article key={cl.chunk_id} className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ink-muted)]">
                <div className="font-mono-id font-semibold text-[var(--accent)]">
                  {cl.section_number ? `Sec. ${cl.section_number}` : `Clause #${cl.ordinal}`}
                  {cl.heading ? ` — ${cl.heading}` : ""}
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-mono-id uppercase">{cl.version_code}</span>
                  {cl.canonical_url && (
                    <a href={cl.canonical_url} target="_blank" rel="noreferrer" className="text-[var(--link)] hover:underline">
                      GovInfo XML
                    </a>
                  )}
                </div>
              </div>
              <p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-[var(--ink)]">
                <LegalText text={cl.clause_excerpt || ""} congress={Number(congress)} enabled={highlightCitations} />
              </p>
            </article>
          ))}
        </section>
      )}

      {tab === "sponsors" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">Sponsors</h2>
            <div className="space-y-2 text-xs">
              {(data.sponsors || []).map((s: any, idx: number) => (
                <div key={idx} className="flex items-center justify-between rounded border border-[var(--border)] bg-[var(--surface-elevated)] px-3 py-2">
                  <button
                    type="button"
                    onClick={() => onOpenPerson(s.member_namespace, s.member_external_id)}
                    className="font-medium text-[var(--link)] hover:underline cursor-pointer"
                  >
                    {s.full_name || `${s.member_namespace}:${s.member_external_id}`}
                  </button>
                  <span className="font-mono-id uppercase text-[var(--ink-muted)]">{s.role}</span>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === "votes" && (
        <div>
          <section className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">Roll-Call Votes</h2>
            {(data.roll_calls || []).length === 0 ? (
              <p className="text-xs text-[var(--ink-muted)]">No roll-call votes linked to this bill.</p>
            ) : (
              <div className="space-y-2 text-xs">
                {(data.roll_calls || []).map((rc: any) => (
                  <div key={rc.roll_call_id} className="rounded border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
                    <div className="font-mono-id text-[10px] text-[var(--ink-muted)]">
                      {fmtDate(rc.occurred_at)} · {rc.chamber} · {rc.result}
                    </div>
                    <div className="mt-1">{rc.question || rc.external_id}</div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {tab === "lobbying" && data.lobbying_problem && (
        <p className="rounded-lg border border-[var(--border)] p-4 text-sm text-[var(--ink-muted)]">{data.lobbying_problem}</p>
      )}
      {tab === "lobbying" && !data.lobbying_problem && (
        <BillLobbying lobbying={data.lobbying ?? null} reports={data.lobbying_links || []} name={`${bill.legislative_session}-${bill.bill_type}-${bill.bill_number}`} />
      )}
    </div>
  );
}
