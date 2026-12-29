import { useEffect, useState } from "react";
import { ArrowLeft, Download, ExternalLink, Printer, ShieldCheck, AlertTriangle } from "lucide-react";
import { apiClient, fmtDate, fmtNum, fmtUsd } from "../api";
import { BriefPanel } from "./BriefPanel";
import { ReportCard } from "./ReportCard";

interface PersonDossierProps {
  namespace: string;
  externalId: string;
  onBack: () => void;
  onOpenBill: (congress: string, billType: string, billNumber: string) => void;
  onOpenStateBill?: (jurisdiction: string, session: string, billType: string, billNumber: string) => void;
}

type TabKey = "timeline" | "card" | "finance" | "donors" | "legislation" | "committees";

export function PersonDossier({
  namespace,
  externalId,
  onBack,
  onOpenBill,
  onOpenStateBill,
}: PersonDossierProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<TabKey>("timeline");
  const [donors, setDonors] = useState<any>(null);
  const [donorsLoading, setDonorsLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    setDonors(null);
    apiClient
      .getPerson(namespace, externalId)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load dossier"))
      .finally(() => setLoading(false));
  }, [namespace, externalId]);

  useEffect(() => {
    if (tab !== "donors" || donors !== null || donorsLoading) return;
    setDonorsLoading(true);
    apiClient
      .getPersonIndividualDonors(namespace, externalId, 25)
      .then(setDonors)
      .catch((err) =>
        setDonors({
          available: false,
          reason: err instanceof Error ? err.message : "Failed to load cold-tier donor summary",
        })
      )
      .finally(() => setDonorsLoading(false));
  }, [tab, donors, donorsLoading, namespace, externalId]);

  if (loading) {
    return <div className="py-16 text-center text-sm text-[var(--ink-muted)]">Loading verified politician dossier...</div>;
  }
  if (error || !data) {
    return (
      <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-6 text-sm">
        <p className="font-semibold text-red-300">{error || "Dossier not found"}</p>
        <button type="button" onClick={onBack} className="mt-3 text-xs text-[var(--link)] hover:underline cursor-pointer">
          Return to search
        </button>
      </div>
    );
  }

  const person = data.person || {};
  const overview = data.overview || {};
  const pac = data.pac_summary || {};
  const stateProfiles: any[] = data.state_voting_profiles || [];
  const executiveTerms: any[] = data.executive_terms || [];
  const totalStateVotes = stateProfiles.reduce(
    (acc: number, row: any) => acc + (Number(row.total_recorded_votes) || 0),
    0
  );
  const bioguide: string | undefined = (data.identifiers || []).find((id: any) => id.namespace === "bioguide")?.external_id;
  const encodedExtId = externalId.split("/").map(encodeURIComponent).join("/");
  const exportBase = `/api/person/${encodeURIComponent(namespace)}/${encodedExtId}/export`;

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
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium hover:border-[var(--ink-muted)] cursor-pointer"
          >
            <Printer className="h-3.5 w-3.5" /> Print / PDF
          </button>
          <a
            href={`${exportBase}?format=json`}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium hover:border-[var(--ink-muted)]"
          >
            <Download className="h-3.5 w-3.5" /> JSON
          </a>
          <a
            href={`${exportBase}?format=csv`}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium hover:border-[var(--ink-muted)]"
          >
            <Download className="h-3.5 w-3.5" /> CSV Timeline
          </a>
        </div>
      </div>

      {/* Header Card */}
      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="mb-1 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-widest text-[var(--accent)]">
              <span>Politician Dossier</span>
              <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] text-emerald-400">
                <ShieldCheck className="h-3 w-3" /> {overview.reliability_tier || "established"}
              </span>
            </div>
            <h1 className="font-editorial text-3xl font-bold tracking-tight">{person.full_name}</h1>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {(data.identifiers || []).map((id: any) => (
                <span
                  key={`${id.namespace}:${id.external_id}`}
                  className="font-mono-id rounded border border-[var(--border)] bg-[var(--surface-elevated)] px-2 py-0.5 text-[11px] text-[var(--ink-muted)]"
                >
                  {id.namespace}:<strong className="text-[var(--ink)]">{id.external_id}</strong>
                </span>
              ))}
            </div>
          </div>
          <BriefPanel
            payload={{ kind: "person", namespace, external_id: externalId }}
            subjectLabel={person.full_name}
          />
        </div>

        {/* KPI Strip: PAC direct vs outside FOR vs outside AGAINST always separated */}
        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">FEC Receipts ({overview.earliest_fec_cycle || "—"}–{overview.latest_fec_cycle || "—"})</div>
            <div className="font-mono-id mt-1 text-lg font-bold">{fmtUsd(overview.fec_total_receipts)}</div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Direct PAC Contrib. (24K/24Z)</div>
            <div className="font-mono-id mt-1 text-lg font-bold text-[var(--support)]">{fmtUsd(pac.direct_contributions)}</div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Outside PAC FOR (24E)</div>
            <div className="font-mono-id mt-1 text-lg font-bold text-sky-400">{fmtUsd(pac.outside_spending_support)}</div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Outside PAC AGAINST (24A)</div>
            <div className="font-mono-id mt-1 text-lg font-bold text-[var(--oppose)]">{fmtUsd(pac.outside_spending_oppose)}</div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Recorded Votes</div>
            <div className="font-mono-id mt-1 text-lg font-bold">
              {fmtNum(overview.career_recorded_votes ?? (totalStateVotes > 0 ? totalStateVotes : null))}
            </div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Bills Sponsored</div>
            <div className="font-mono-id mt-1 text-lg font-bold">
              {fmtNum(overview.career_bills_sponsored ?? ((data.sponsored_bills || []).length || null))}
            </div>
          </div>
        </div>
        <p className="mt-2 text-[11px] text-[var(--ink-muted)]">
          Note: Direct PAC contributions (FEC 24K/24Z) and independent outside expenditures supporting (24E) or opposing (24A) are always reported separately and never combined into one sum.
        </p>
      </section>

      {/* Tabs */}
      <div className="no-print flex flex-wrap gap-2 border-b border-[var(--border)] pb-2">
        {(
          [
            ["timeline", `Evidence Timeline (${(data.timeline || []).length})`],
            ...(bioguide ? ([["card", "Report Card"]] as Array<[TabKey, string]>) : []),
            ["finance", `Campaign Finance & PACs (${(data.campaign_finance || []).length} cycles)`],
            ["donors", "Individual Donors (Cold Tier)"],
            ["legislation", `Bills & Votes (${(data.sponsored_bills || []).length} / ${(data.recent_votes || []).length})`],
            ["committees", `Committees (${(data.committees || []).length})`],
          ] as Array<[TabKey, string]>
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

      {/* Tab Content */}
      {tab === "timeline" && (
        <section className="space-y-2">
          {(data.timeline || []).map((item: any, idx: number) => (
            <div
              key={idx}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-sm"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--ink-muted)]">
                  <span className="font-mono-id">{fmtDate(item.occurred_at)}</span>
                  <span className="rounded bg-[var(--surface-elevated)] px-1.5 py-0.5 uppercase tracking-wider">
                    {item.domain}
                  </span>
                  <span className="rounded bg-emerald-500/10 px-1.5 py-0.5 text-emerald-400">
                    {item.reliability_tier}
                  </span>
                </div>
                <div className="mt-1 font-medium">{item.title}</div>
              </div>
              <div className="flex items-center gap-3">
                {item.amount !== null && item.amount !== undefined && (
                  <span className="font-mono-id text-sm font-semibold">{fmtUsd(item.amount)}</span>
                )}
                {item.canonical_url && (
                  <a
                    href={item.canonical_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-[var(--link)] hover:underline"
                  >
                    Source <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
            </div>
          ))}
        </section>
      )}

      {tab === "card" && bioguide && <ReportCard bioguide={bioguide} />}

      {tab === "finance" && (
        <div className="space-y-6">
          <section className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
            <div className="border-b border-[var(--border)] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              FEC Candidate Cycle Summaries (1980–2026)
            </div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
                <tr>
                  <th className="px-4 py-2">Cycle</th>
                  <th className="px-4 py-2">FEC ID</th>
                  <th className="px-4 py-2">State/Dist</th>
                  <th className="px-4 py-2 text-right">Total Receipts</th>
                  <th className="px-4 py-2 text-right">Individuals</th>
                  <th className="px-4 py-2 text-right">PACs</th>
                  <th className="px-4 py-2 text-right">Disbursements</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)] font-mono-id">
                {(data.campaign_finance || []).map((cf: any) => (
                  <tr key={`${cf.cycle}-${cf.fec_candidate_id}`}>
                    <td className="px-4 py-2 font-semibold">{cf.cycle}</td>
                    <td className="px-4 py-2">
                      <a
                        href={`https://www.fec.gov/data/candidate/${cf.fec_candidate_id}/?cycle=${cf.cycle}`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[var(--link)] hover:underline"
                      >
                        {cf.fec_candidate_id}
                      </a>
                    </td>
                    <td className="px-4 py-2 font-sans">{cf.office_state || "—"} {cf.office_district || ""}</td>
                    <td className="px-4 py-2 text-right">{fmtUsd(cf.total_receipts)}</td>
                    <td className="px-4 py-2 text-right">{fmtUsd(cf.individual_contributions)}</td>
                    <td className="px-4 py-2 text-right">{fmtUsd(cf.pac_contributions)}</td>
                    <td className="px-4 py-2 text-right">{fmtUsd(cf.total_disbursements)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
            <div className="border-b border-[var(--border)] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Top PAC Committee Transfers & Independent Expenditures
            </div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
                <tr>
                  <th className="px-4 py-2">Cycle</th>
                  <th className="px-4 py-2">PAC Committee</th>
                  <th className="px-4 py-2 text-right">Direct (24K/Z)</th>
                  <th className="px-4 py-2 text-right">Outside FOR (24E)</th>
                  <th className="px-4 py-2 text-right">Outside AGAINST (24A)</th>
                  <th className="px-4 py-2 text-right">Txns</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {(data.pac_transfers || []).map((t: any, idx: number) => (
                  <tr key={`${t.cycle}-${t.committee_id}-${idx}`}>
                    <td className="px-4 py-2 font-mono-id">{t.cycle}</td>
                    <td className="px-4 py-2">
                      <div className="font-medium">{t.committee_name || t.committee_id}</div>
                      <div className="font-mono-id text-[10px] text-[var(--ink-muted)]">{t.committee_id}</div>
                    </td>
                    <td className="px-4 py-2 text-right font-mono-id text-[var(--support)]">{fmtUsd(t.contribution_amount)}</td>
                    <td className="px-4 py-2 text-right font-mono-id text-sky-400">{fmtUsd(t.independent_support_amount)}</td>
                    <td className="px-4 py-2 text-right font-mono-id text-[var(--oppose)]">{fmtUsd(t.independent_oppose_amount)}</td>
                    <td className="px-4 py-2 text-right font-mono-id">{fmtNum(t.transaction_count)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}

      {tab === "donors" && (
        <section className="space-y-4">
          {donorsLoading ? (
            <div className="py-10 text-center text-xs text-[var(--ink-muted)]">
              Querying cold-tier FEC Parquet partitions via DuckDB...
            </div>
          ) : !donors || !donors.available ? (
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-5 text-xs text-[var(--ink-muted)]">
              <div className="font-semibold text-[var(--ink)]">Cold-Tier Individual Donor Archive Not Loaded</div>
              <p className="mt-1">{donors?.reason || "No cold-tier FEC indiv Parquet partitions available."}</p>
              {donors?.notice && <p className="mt-2 text-[11px] text-amber-300/80">{donors.notice}</p>}
            </div>
          ) : (
            <div className="space-y-5">
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-[11px] text-[var(--ink-muted)]">
                <strong className="text-[var(--accent)]">Statutory Notice:</strong> {donors.notice}
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3">
                  <div className="text-[11px] text-[var(--ink-muted)]">Itemized Individual Total</div>
                  <div className="font-mono-id mt-1 text-lg font-bold text-[var(--accent)]">
                    {fmtUsd(donors.summary?.total_amount)}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3">
                  <div className="text-[11px] text-[var(--ink-muted)]">Itemized Contributions</div>
                  <div className="font-mono-id mt-1 text-lg font-bold">
                    {fmtNum(donors.summary?.contribution_count)}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3">
                  <div className="text-[11px] text-[var(--ink-muted)]">Memo Rows Excluded (X)</div>
                  <div className="font-mono-id mt-1 text-lg font-bold">
                    {fmtNum(donors.summary?.memo_excluded_count)}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3">
                  <div className="text-[11px] text-[var(--ink-muted)]">Linked FEC Committees</div>
                  <div className="font-mono-id mt-1 text-xs font-semibold text-[var(--ink)]">
                    {(donors.committee_ids || []).join(", ") || "—"}
                  </div>
                </div>
              </div>

              <div className="grid gap-5 lg:grid-cols-3">
                <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
                  <div className="border-b border-[var(--border)] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                    Top Donor States
                  </div>
                  <table className="w-full text-left text-xs">
                    <tbody className="divide-y divide-[var(--border)] font-mono-id">
                      {(donors.top_states || []).slice(0, 12).map((s: any) => (
                        <tr key={s.state}>
                          <td className="px-4 py-2 font-semibold">{s.state}</td>
                          <td className="px-4 py-2 text-right">{fmtUsd(s.total_amount)}</td>
                          <td className="px-4 py-2 text-right text-[var(--ink-muted)]">{fmtNum(s.contribution_count)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
                  <div className="border-b border-[var(--border)] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                    Top Reported Employers
                  </div>
                  <table className="w-full text-left text-xs">
                    <tbody className="divide-y divide-[var(--border)]">
                      {(donors.top_employers || []).slice(0, 12).map((e: any) => (
                        <tr key={e.employer}>
                          <td className="px-4 py-2">{e.employer}</td>
                          <td className="px-4 py-2 text-right font-mono-id">{fmtUsd(e.total_amount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
                  <div className="border-b border-[var(--border)] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                    Top Reported Occupations
                  </div>
                  <table className="w-full text-left text-xs">
                    <tbody className="divide-y divide-[var(--border)]">
                      {(donors.top_occupations || []).slice(0, 12).map((o: any) => (
                        <tr key={o.occupation}>
                          <td className="px-4 py-2">{o.occupation}</td>
                          <td className="px-4 py-2 text-right font-mono-id">{fmtUsd(o.total_amount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </section>
      )}

      {tab === "legislation" && (
        <div className="space-y-6">
          {executiveTerms.length > 0 && (
            <section className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
              <div className="border-b border-[var(--border)] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                Executive Branch Terms ({executiveTerms.length})
              </div>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
                  <tr>
                    <th className="px-4 py-2">Office</th>
                    <th className="px-4 py-2">Party</th>
                    <th className="px-4 py-2">Term</th>
                    <th className="px-4 py-2">Entry</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {executiveTerms.map((term: any) => (
                    <tr key={term.membership_id}>
                      <td className="px-4 py-2 font-semibold capitalize">
                        {String(term.role || "").replace(/_/g, " ")}
                      </td>
                      <td className="px-4 py-2">{term.party || "—"}</td>
                      <td className="px-4 py-2 font-mono-id">
                        {fmtDate(term.start_date)} – {fmtDate(term.end_date)}
                      </td>
                      <td className="px-4 py-2 text-[var(--ink-muted)]">{term.how_took_office || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}

          {stateProfiles.length > 0 && (
            <section className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
              <div className="border-b border-[var(--border)] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                State Legislative Voting Profiles ({stateProfiles.length} sessions)
              </div>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
                  <tr>
                    <th className="px-4 py-2">State</th>
                    <th className="px-4 py-2">Session</th>
                    <th className="px-4 py-2">Chamber</th>
                    <th className="px-4 py-2 text-right">Votes</th>
                    <th className="px-4 py-2 text-right">Attendance</th>
                    <th className="px-4 py-2 text-right">Yea / Nay</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)] font-mono-id">
                  {stateProfiles.map((sp: any, idx: number) => (
                    <tr key={`${sp.jurisdiction}-${sp.legislative_session}-${sp.chamber}-${idx}`}>
                      <td className="px-4 py-2 font-semibold uppercase text-sky-300">{sp.jurisdiction}</td>
                      <td className="px-4 py-2">{sp.legislative_session}</td>
                      <td className="px-4 py-2 font-sans capitalize">{sp.chamber}</td>
                      <td className="px-4 py-2 text-right">{fmtNum(sp.total_recorded_votes)}</td>
                      <td className="px-4 py-2 text-right">
                        {sp.attendance_rate !== null && sp.attendance_rate !== undefined
                          ? `${(Number(sp.attendance_rate) * 100).toFixed(1)}%`
                          : "—"}
                      </td>
                      <td className="px-4 py-2 text-right">
                        {fmtNum(sp.yea_votes)} / {fmtNum(sp.nay_votes)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}

          <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Sponsored Bills
            </h2>
            <div className="space-y-2">
              {(data.sponsored_bills || []).map((b: any) => (
                <div key={b.bill_id} className="rounded border border-[var(--border)] bg-[var(--surface-elevated)] p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        b.jurisdiction === "us"
                          ? onOpenBill(b.legislative_session, b.bill_type, b.bill_number)
                          : onOpenStateBill?.(
                              b.jurisdiction,
                              b.legislative_session,
                              b.bill_type,
                              b.bill_number
                            )
                      }
                      className="font-mono-id font-semibold text-[var(--accent)] hover:underline cursor-pointer"
                    >
                      {b.jurisdiction !== "us" ? `${String(b.jurisdiction).toUpperCase()} · ` : ""}
                      {b.legislative_session} {String(b.bill_type).toUpperCase()} {b.bill_number}
                    </button>
                    <span className="font-mono-id text-[var(--ink-muted)]">{fmtDate(b.introduced_date)}</span>
                  </div>
                  <div className="mt-1 text-sm">{b.title || "Untitled"}</div>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Recent Roll-Call Votes
            </h2>
            <div className="space-y-2">
              {(data.recent_votes || []).map((v: any) => (
                <div key={v.roll_call_id} className="rounded border border-[var(--border)] bg-[var(--surface-elevated)] p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-id font-semibold uppercase">{v.position}</span>
                    <span className="font-mono-id text-[var(--ink-muted)]">{fmtDate(v.occurred_at)} · {v.chamber}</span>
                  </div>
                  <div className="mt-1">{v.question || v.bill_title || v.roll_call_external_id}</div>
                </div>
              ))}
            </div>
          </section>
          </div>
        </div>
      )}

      {tab === "committees" && (
        <section className="grid gap-3 sm:grid-cols-2">
          {(data.committees || []).length === 0 ? (
            <div className="text-xs text-[var(--ink-muted)]">No current committee assignments recorded.</div>
          ) : (
            (data.committees || []).map((c: any) => (
              <div key={c.thomas_key} className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 text-xs">
                <div className="font-semibold text-sm">{c.committee_name}</div>
                <div className="mt-1 text-[var(--ink-muted)]">
                  {c.committee_chamber} · {c.committee_title || "Member"} · Rank {c.committee_rank ?? "—"}
                </div>
              </div>
            ))
          )}
        </section>
      )}

      {/* Coverage Notes */}
      <footer className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-xs text-[var(--ink-muted)]">
        <div className="mb-1 flex items-center gap-1.5 font-semibold text-[var(--accent)]">
          <AlertTriangle className="h-3.5 w-3.5" /> Coverage & Methodology Notes
        </div>
        <ul className="list-disc space-y-0.5 pl-5">
          {(data.coverage_notes || []).map((note: string, idx: number) => (
            <li key={idx}>{note}</li>
          ))}
        </ul>
      </footer>
    </div>
  );
}
