import { useEffect, useState } from "react";
import { ArrowLeft, Download, ExternalLink, Printer, ShieldCheck, AlertTriangle } from "lucide-react";
import { apiClient, fmtDate, fmtNum, fmtUsd } from "../api";
import { BriefPanel } from "./BriefPanel";

interface OrganizationDossierProps {
  namespace: string;
  externalId: string;
  onBack: () => void;
  onOpenBill: (congress: string, billType: string, billNumber: string) => void;
}

type OrgTab = "timeline" | "nonprofit" | "lobbying" | "awards";

export function OrganizationDossier({
  namespace,
  externalId,
  onBack,
  onOpenBill,
}: OrganizationDossierProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<OrgTab>("timeline");

  useEffect(() => {
    setLoading(true);
    setError(null);
    apiClient
      .getOrganization(namespace, externalId)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load organization"))
      .finally(() => setLoading(false));
  }, [namespace, externalId]);

  if (loading) {
    return <div className="py-16 text-center text-sm text-[var(--ink-muted)]">Loading verified organization dossier...</div>;
  }
  if (error || !data) {
    return (
      <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-6 text-sm">
        <p className="font-semibold text-red-300">{error || "Organization not found"}</p>
        <button type="button" onClick={onBack} className="mt-3 text-xs text-[var(--link)] hover:underline cursor-pointer">
          Return to search
        </button>
      </div>
    );
  }

  const org = data.organization || {};
  const ov = data.overview || {};
  const np = data.nonprofit_summary || null;
  const exportBase = `/api/organization/${encodeURIComponent(namespace)}/${encodeURIComponent(externalId)}/export`;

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

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="mb-1 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-widest text-[var(--accent)]">
              <span>Organization Dossier · {org.organization_type || "entity"}</span>
              <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] text-emerald-400">
                <ShieldCheck className="h-3 w-3" /> {ov.reliability_tier || "established"}
              </span>
            </div>
            <h1 className="font-editorial text-3xl font-bold tracking-tight">{org.name}</h1>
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
            payload={{ kind: "organization", namespace, external_id: externalId }}
            subjectLabel={org.name}
          />
        </div>

        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">IRS Form 990 Filings</div>
            <div className="font-mono-id mt-1 text-lg font-bold">{fmtNum(ov.irs_990_filing_count)}</div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Senate LDA Filings</div>
            <div className="font-mono-id mt-1 text-lg font-bold">
              {fmtNum((ov.lda_registrant_filing_count || 0) + (ov.lda_client_filing_count || 0))}
            </div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">USAspending Awards</div>
            <div className="font-mono-id mt-1 text-lg font-bold text-[var(--support)]">
              {fmtUsd(ov.federal_award_total_amount)}
            </div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Linked Evidence Records</div>
            <div className="font-mono-id mt-1 text-lg font-bold">{fmtNum(ov.total_linked_evidence_records)}</div>
          </div>
        </div>
      </section>

      <div className="no-print flex flex-wrap gap-2 border-b border-[var(--border)] pb-2">
        {(
          [
            ["timeline", `Timeline (${(data.timeline || []).length})`],
            ["nonprofit", `IRS Form 990 (${np ? fmtNum(np.filing_count) : "0"})`],
            ["lobbying", `Senate LDA & Bills (${(data.lobbying_filings || []).length})`],
            ["awards", `USAspending Awards (${(data.federal_awards || []).length})`],
          ] as Array<[OrgTab, string]>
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

      {tab === "timeline" && (
        <section className="space-y-2">
          {(data.timeline || []).length === 0 ? (
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 text-xs text-[var(--ink-muted)]">
              No dated lobbying or award timeline rows for this organization yet. Check the IRS Form 990 tab for nonprofit filing summaries.
            </div>
          ) : (
            (data.timeline || []).map((item: any, idx: number) => (
              <div
                key={idx}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-sm"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-[11px] text-[var(--ink-muted)]">
                    <span className="font-mono-id">{fmtDate(item.occurred_at)}</span>
                    <span className="rounded bg-[var(--surface-elevated)] px-1.5 py-0.5 uppercase">{item.domain}</span>
                    <span className="rounded bg-emerald-500/10 px-1.5 py-0.5 text-emerald-400">{item.reliability_tier}</span>
                  </div>
                  <div className="mt-1 font-medium">{item.title}</div>
                </div>
                <div className="flex items-center gap-3">
                  {item.amount !== null && item.amount !== undefined && (
                    <span className="font-mono-id text-sm font-semibold">{fmtUsd(item.amount)}</span>
                  )}
                  {item.canonical_url && (
                    <a href={item.canonical_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-[var(--link)] hover:underline">
                      Source <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>
            ))
          )}
        </section>
      )}

      {tab === "nonprofit" && (
        <section className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-5 text-sm">
          {!np ? (
            <p className="text-xs text-[var(--ink-muted)]">No IRS Form 990 TEOS filings linked to this organization.</p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-4">
              <div>
                <div className="text-xs text-[var(--ink-muted)]">EIN</div>
                <div className="font-mono-id mt-1 font-semibold">{np.ein}</div>
              </div>
              <div>
                <div className="text-xs text-[var(--ink-muted)]">Filings (2017–2026)</div>
                <div className="font-mono-id mt-1 font-semibold">{fmtNum(np.filing_count)}</div>
              </div>
              <div>
                <div className="text-xs text-[var(--ink-muted)]">Return Types</div>
                <div className="font-mono-id mt-1 font-semibold">{np.return_types || "—"}</div>
              </div>
              <div>
                <div className="text-xs text-[var(--ink-muted)]">Tax Period Span</div>
                <div className="font-mono-id mt-1 font-semibold">
                  {np.earliest_tax_period || "—"} → {np.latest_tax_period || "—"}
                </div>
              </div>
            </div>
          )}
        </section>
      )}

      {tab === "lobbying" && (
        <div className="space-y-6">
          <section className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
            <div className="border-b border-[var(--border)] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Senate LDA Lobbying Filings
            </div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
                <tr>
                  <th className="px-4 py-2">Year / Period</th>
                  <th className="px-4 py-2">Registrant</th>
                  <th className="px-4 py-2">Client</th>
                  <th className="px-4 py-2 text-right">Income</th>
                  <th className="px-4 py-2 text-right">Expenses</th>
                  <th className="px-4 py-2">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {(data.lobbying_filings || []).map((f: any) => (
                  <tr key={f.filing_uuid}>
                    <td className="px-4 py-2 font-mono-id">{f.filing_year} {f.filing_period}</td>
                    <td className="px-4 py-2">{f.registrant_name}</td>
                    <td className="px-4 py-2">{f.client_name}</td>
                    <td className="px-4 py-2 text-right font-mono-id">{fmtUsd(f.lobbying_income)}</td>
                    <td className="px-4 py-2 text-right font-mono-id">{fmtUsd(f.lobbying_expenses)}</td>
                    <td className="px-4 py-2">
                      {f.canonical_url && (
                        <a href={f.canonical_url} target="_blank" rel="noreferrer" className="text-[var(--link)] hover:underline">
                          LDA
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
            <div className="border-b border-[var(--border)] px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Bills Mentioned in Lobbying Disclosures
            </div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
                <tr>
                  <th className="px-4 py-2">Year</th>
                  <th className="px-4 py-2">Citation</th>
                  <th className="px-4 py-2">Congress</th>
                  <th className="px-4 py-2">Link Status</th>
                  <th className="px-4 py-2">Issue</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {(data.lobbying_bill_links || []).map((l: any, idx: number) => (
                  <tr key={`${l.filing_uuid}-${idx}`}>
                    <td className="px-4 py-2 font-mono-id">{l.filing_year}</td>
                    <td className="px-4 py-2 font-mono-id">
                      {l.bill_link_status === "matched_by_identifier" && l.inferred_congress && l.bill_type && l.bill_number ? (
                        <button
                          type="button"
                          onClick={() => onOpenBill(String(l.inferred_congress), l.bill_type, String(l.bill_number))}
                          className="text-[var(--accent)] hover:underline cursor-pointer"
                        >
                          {l.raw_bill_citation}
                        </button>
                      ) : (
                        l.raw_bill_citation
                      )}
                    </td>
                    <td className="px-4 py-2 font-mono-id">{l.inferred_congress || "—"}</td>
                    <td className="px-4 py-2">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                          l.bill_link_status === "matched_by_identifier"
                            ? "bg-emerald-500/15 text-emerald-400"
                            : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {l.bill_link_status}
                      </span>
                    </td>
                    <td className="px-4 py-2 font-mono-id">{l.issue_code}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}

      {tab === "awards" && (
        <section className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
              <tr>
                <th className="px-4 py-2">Award ID</th>
                <th className="px-4 py-2">Agency</th>
                <th className="px-4 py-2">District</th>
                <th className="px-4 py-2 text-right">Amount</th>
                <th className="px-4 py-2">Description</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {(data.federal_awards || []).map((a: any) => (
                <tr key={a.award_id}>
                  <td className="px-4 py-2 font-mono-id">{a.award_id}</td>
                  <td className="px-4 py-2">{a.awarding_agency}</td>
                  <td className="px-4 py-2 font-mono-id">{a.congressional_district_geoid || a.place_of_performance_state_code || "—"}</td>
                  <td className="px-4 py-2 text-right font-mono-id text-[var(--support)]">{fmtUsd(a.award_amount)}</td>
                  <td className="px-4 py-2 max-w-md truncate">{a.description || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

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
