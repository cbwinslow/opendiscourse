import { useEffect, useState } from "react";
import { ArrowLeft, Printer, ShieldCheck, Landmark } from "lucide-react";
import { apiClient, fmtDate, fmtNum } from "../api";
import { BriefPanel } from "./BriefPanel";

interface StateBillDossierProps {
  jurisdiction: string;
  session: string;
  billType: string;
  billNumber: string;
  onBack: () => void;
  onOpenPerson: (ns: string, id: string) => void;
}

type StateBillTab = "actions" | "sponsors" | "votes";

export function StateBillDossier({
  jurisdiction,
  session,
  billType,
  billNumber,
  onBack,
  onOpenPerson,
}: StateBillDossierProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<StateBillTab>("actions");

  useEffect(() => {
    setLoading(true);
    setError(null);
    apiClient
      .getStateBill(jurisdiction, session, billType, billNumber)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load state bill"))
      .finally(() => setLoading(false));
  }, [jurisdiction, session, billType, billNumber]);

  if (loading) {
    return (
      <div className="py-16 text-center text-sm text-[var(--ink-muted)]">
        Loading state bill & governor actions...
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-6 text-sm">
        <p className="font-semibold text-red-300">{error || "State bill not found"}</p>
        <button
          type="button"
          onClick={onBack}
          className="mt-3 text-xs text-[var(--link)] hover:underline cursor-pointer"
        >
          Return to search
        </button>
      </div>
    );
  }

  const bill = data.bill || {};
  const govActions = data.governor_actions || [];
  const actions = data.actions || [];
  const sponsors = data.sponsors || [];
  const rollCalls = data.roll_calls || [];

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
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium hover:border-[var(--ink-muted)] cursor-pointer"
        >
          <Printer className="h-3.5 w-3.5" /> Print / PDF
        </button>
      </div>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <div className="mb-1 flex flex-wrap items-center gap-2 text-[11px] font-semibold uppercase tracking-widest text-[var(--accent)]">
              <span className="rounded bg-sky-500/20 px-2 py-0.5 font-mono-id text-[10px] text-sky-300">
                STATE · {String(bill.jurisdiction || jurisdiction).toUpperCase()}
              </span>
              <span className="font-mono-id">
                Session {bill.legislative_session} · {String(bill.bill_type).toUpperCase()} {bill.bill_number}
              </span>
              <span className="inline-flex items-center gap-1 rounded bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-400">
                <ShieldCheck className="h-3 w-3" /> {bill.reliability_tier || "established"}
              </span>
            </div>
            <h1 className="font-editorial text-2xl font-bold leading-snug sm:text-3xl">
              {bill.title || "Untitled State Bill"}
            </h1>
            <div className="mt-2 text-xs text-[var(--ink-muted)]">
              Introduced {fmtDate(bill.introduced_date)} · Latest action {fmtDate(bill.latest_action_date)}:{" "}
              {bill.latest_action || "—"}
            </div>
          </div>
          <BriefPanel
            payload={{
              kind: "state_bill",
              jurisdiction,
              session,
              bill_type: billType,
              bill_number: billNumber,
            }}
            subjectLabel={`${jurisdiction.toUpperCase()} ${session} ${billType.toUpperCase()} ${billNumber}`}
          />
        </div>

        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Sponsors / Cosponsors</div>
            <div className="font-mono-id mt-1 text-lg font-bold">
              {fmtNum(bill.sponsor_count)} / {fmtNum(bill.cosponsor_count)}
            </div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Governor Actions</div>
            <div className="font-mono-id mt-1 text-lg font-bold text-[var(--accent)]">
              {fmtNum(govActions.length)}
            </div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Legislative Actions</div>
            <div className="font-mono-id mt-1 text-lg font-bold">{fmtNum(actions.length)}</div>
          </div>
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-3">
            <div className="text-[11px] text-[var(--ink-muted)]">Roll-Call Votes</div>
            <div className="font-mono-id mt-1 text-lg font-bold">{fmtNum(bill.linked_roll_call_count)}</div>
          </div>
        </div>
      </section>

      {govActions.length > 0 && (
        <section className="rounded-xl border border-amber-500/40 bg-amber-500/5 p-5">
          <h2 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--accent)]">
            <Landmark className="h-4 w-4" /> Governor Executive Actions ({govActions.length})
          </h2>
          <div className="space-y-2">
            {govActions.map((ga: any) => (
              <div
                key={ga.bill_action_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-2.5 text-xs"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded px-2 py-0.5 font-mono-id text-[10px] font-semibold uppercase ${
                      ga.action_category === "vetoed"
                        ? "bg-red-500/20 text-red-300"
                        : ga.action_category === "signed" || ga.action_category === "became_law"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-[var(--surface-elevated)] text-[var(--ink-muted)]"
                    }`}
                  >
                    {String(ga.action_category || "").replace(/_/g, " ")}
                  </span>
                  <span className="text-[var(--ink)]">{ga.description}</span>
                </div>
                <span className="font-mono-id text-[var(--ink-muted)]">{fmtDate(ga.action_date)}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="no-print flex flex-wrap gap-2 border-b border-[var(--border)] pb-2">
        {(
          [
            ["actions", `Legislative Actions (${actions.length})`],
            ["sponsors", `Sponsors (${sponsors.length})`],
            ["votes", `Roll-Call Votes (${rollCalls.length})`],
          ] as Array<[StateBillTab, string]>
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

      {tab === "actions" && (
        <section className="space-y-2">
          {actions.length === 0 ? (
            <div className="text-xs text-[var(--ink-muted)]">No legislative actions recorded.</div>
          ) : (
            actions.map((a: any) => (
              <div
                key={a.bill_action_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-xs"
              >
                <div className="flex-1 text-[var(--ink)]">{a.description}</div>
                <span className="font-mono-id text-[var(--ink-muted)]">{fmtDate(a.action_date)}</span>
              </div>
            ))
          )}
        </section>
      )}

      {tab === "sponsors" && (
        <section className="grid gap-2.5 sm:grid-cols-2">
          {sponsors.length === 0 ? (
            <div className="text-xs text-[var(--ink-muted)]">No sponsors recorded.</div>
          ) : (
            sponsors.map((sp: any, idx: number) => (
              <div
                key={`${sp.member_namespace}-${sp.member_external_id}-${idx}`}
                className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3 text-xs"
              >
                <div>
                  {sp.member_namespace && sp.member_external_id ? (
                    <button
                      type="button"
                      onClick={() => onOpenPerson(sp.member_namespace, sp.member_external_id)}
                      className="font-semibold text-[var(--link)] hover:underline cursor-pointer"
                    >
                      {sp.full_name || sp.member_external_id}
                    </button>
                  ) : (
                    <span className="font-semibold">{sp.full_name || "Unknown"}</span>
                  )}
                  <div className="font-mono-id text-[10px] text-[var(--ink-muted)]">
                    {sp.member_namespace}:{sp.member_external_id}
                  </div>
                </div>
                <span className="rounded bg-[var(--surface-elevated)] px-2 py-0.5 uppercase text-[10px] text-[var(--ink-muted)]">
                  {sp.role}
                </span>
              </div>
            ))
          )}
        </section>
      )}

      {tab === "votes" && (
        <section className="space-y-2">
          {rollCalls.length === 0 ? (
            <div className="text-xs text-[var(--ink-muted)]">No roll-call votes linked to this bill.</div>
          ) : (
            rollCalls.map((rc: any) => (
              <div
                key={rc.roll_call_id}
                className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono-id font-semibold uppercase text-[var(--accent)]">
                    {rc.chamber} · {rc.result || "recorded"}
                  </span>
                  <span className="font-mono-id text-[var(--ink-muted)]">{fmtDate(rc.occurred_at)}</span>
                </div>
                <div className="mt-1 text-sm">{rc.question || rc.external_id}</div>
              </div>
            ))
          )}
        </section>
      )}
    </div>
  );
}
