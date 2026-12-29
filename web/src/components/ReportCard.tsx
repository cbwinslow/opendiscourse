import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { apiClient, fmtNum, fmtUsd, saveCsv, type CardMeasure, type CardSeat } from "../api";

function figure(measure: CardMeasure, value: number): string {
  if (measure.unit === "share") return `${(value * 100).toFixed(1)}%`;
  return measure.unit === "scale" ? value.toFixed(2) : value.toLocaleString(undefined, { maximumFractionDigits: 1 });
}

function basis(measure: CardMeasure): string | null {
  if (measure.unit !== "share" || measure.numerator === null || measure.denominator === null) return null;
  const show = measure.measure.startsWith("money_") ? fmtUsd : fmtNum;
  return `${show(measure.numerator)} of ${show(measure.denominator)}`;
}

/** Two marks on one line: the member (filled) and the middle member (outline). It shows distance, not better or worse. */
function Marks({ measure }: { measure: CardMeasure }) {
  if (measure.value === null || measure.peer_median === null || measure.unit === "count") return null;
  const place = (v: number) => `${Math.min(100, Math.max(0, measure.unit === "scale" ? (v + 1) * 50 : v * 100))}%`;
  return (
    <div className="relative h-3 w-32" aria-hidden="true">
      <div className="absolute inset-x-0 top-1/2 h-px bg-[var(--border)]" />
      <span className="absolute top-0.5 h-2 w-2 -translate-x-1/2 rounded-full border border-[var(--ink-muted)]" style={{ left: place(measure.peer_median) }} />
      <span className="absolute top-0.5 h-2 w-2 -translate-x-1/2 rounded-full bg-[var(--accent)]" style={{ left: place(measure.value) }} />
    </div>
  );
}

/** The approved measures of one member and Congress beside the middle member of the same party. No total, grade or rank. */
export function ReportCard({ bioguide }: { bioguide: string }) {
  const [seats, setSeats] = useState<CardSeat[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState(0);

  useEffect(() => {
    let current = true;
    setSeats(null);
    setError(null);
    setChosen(0);
    apiClient
      .getReportCard(bioguide)
      .then((card) => current && setSeats(card.seats))
      .catch((err) => current && setError(err instanceof Error ? err.message : "The report card could not be loaded"));
    return () => {
      current = false;
    };
  }, [bioguide]);

  if (error) return <p className="rounded-lg border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">{error}</p>;
  if (!seats) return <p className="py-10 text-center text-xs text-[var(--ink-muted)]">Loading the report card...</p>;
  const seat = seats[chosen];
  if (!seat) {
    return (
      <p className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-5 text-xs text-[var(--ink-muted)]">
        No report card. The measures cover members of Congress since the 93rd Congress (1973).
      </p>
    );
  }
  const download = () =>
    saveCsv(
      `report-card-${bioguide}-${seat.congress}-${seat.chamber}`,
      seat.measures.map((m) => ({
        congress: seat.congress,
        chamber: seat.chamber,
        party: seat.party,
        measure: m.label,
        unit: m.unit,
        value: m.value,
        numerator: m.numerator,
        denominator: m.denominator,
        middle_member: m.peer_median,
        members_compared: m.peer_members,
        not_compared: m.why_not_compared,
        fec_candidate_id: m.fec_candidate_id,
        election_cycle: m.election_cycle,
        reliability: m.reliability_tier,
      }))
    );

  return (
    <section className="rounded-lg border border-[var(--border)] bg-[var(--surface)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] px-4 py-3">
        <label className="flex items-center gap-2 text-xs">
          <span className="font-semibold">Congress</span>
          <select
            value={chosen}
            onChange={(event) => setChosen(Number(event.target.value))}
            className="rounded-md border border-[var(--border)] bg-[var(--surface-elevated)] px-2 py-1 text-xs"
          >
            {seats.map((s, index) => (
              <option key={`${s.congress}-${s.chamber}`} value={index}>
                {s.congress} ({1787 + 2 * s.congress}–{1788 + 2 * s.congress}), {s.chamber === "house" ? "House" : "Senate"}, {s.party}-{s.state}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          onClick={download}
          className="no-print inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] px-3 py-1.5 text-xs font-medium hover:border-[var(--ink-muted)] cursor-pointer"
        >
          <Download className="h-3.5 w-3.5" /> CSV
        </button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--ink-muted)]">
            <tr>
              <th className="px-4 py-2">Measure</th>
              <th className="px-4 py-2">This member</th>
              <th className="px-4 py-2">Middle member, same party and chamber</th>
              <th className="px-4 py-2">Reliability</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {seat.measures.map((m) => (
              <tr key={`${m.measure}-${m.fec_candidate_id ?? ""}`}>
                <td className="px-4 py-2">
                  {m.label}
                  {m.fec_candidate_id && (
                    <span className="block text-[10px] text-[var(--ink-muted)]">
                      {m.election_cycle} election, {m.fec_candidate_id}
                    </span>
                  )}
                </td>
                <td className="px-4 py-2">
                  {m.value === null ? (
                    <span className="text-[var(--ink-muted)]">{m.comparison === "not_applicable" ? "Does not apply: neither Democrat nor Republican" : "Nothing recorded"}</span>
                  ) : (
                    <>
                      <span className="font-mono-id text-sm font-semibold">{figure(m, m.value)}</span>
                      <span className="block text-[10px] text-[var(--ink-muted)]">{basis(m)}</span>
                    </>
                  )}
                </td>
                <td className="px-4 py-2">
                  {m.peer_median !== null ? (
                    <>
                      <span className="font-mono-id">{figure(m, m.peer_median)}</span>
                      <span className="text-[10px] text-[var(--ink-muted)]"> · {fmtNum(m.peer_members)} members compared</span>
                      <Marks measure={m} />
                    </>
                  ) : (
                    <span className="text-[var(--ink-muted)]">{m.why_not_compared ?? ""}</span>
                  )}
                </td>
                <td className="px-4 py-2 text-[var(--ink-muted)]">{m.reliability_tier}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="list-disc space-y-1 border-t border-[var(--border)] px-8 py-3 text-[11px] text-[var(--ink-muted)]">
        {seat.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
    </section>
  );
}
