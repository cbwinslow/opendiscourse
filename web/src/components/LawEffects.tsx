import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { apiClient, fmtNum, saveCsv, type LawEffects } from "../api";

const FIRST = 25;
const SAFE_URL = /^https:\/\//;

function Heading({ text, onDownload }: { text: string; onDownload?: () => void }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] px-4 py-3">
      <h3 className="text-sm font-semibold">{text}</h3>
      {onDownload && (
        <button
          type="button"
          onClick={onDownload}
          className="no-print inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] px-3 py-1.5 text-xs font-medium hover:border-[var(--ink-muted)] cursor-pointer"
        >
          <Download className="h-3.5 w-3.5" /> CSV
        </button>
      )}
    </div>
  );
}

type Regulation = LawEffects["regulations"][number] & { sections?: string[] };

function Regulations({ list, verb }: { list: Regulation[]; verb: string }) {
  return (
    <ul className="divide-y divide-[var(--border)] text-xs">
      {list.map((r) => (
        <li key={`${r.cfr_title}-${r.cfr_part}`} className="flex flex-wrap items-baseline gap-x-3 px-4 py-2">
          <span className="font-mono-id font-semibold">
            {r.cfr_title} CFR {r.cfr_part}
          </span>
          <span>{r.heading}</span>
          <span className="text-[10px] text-[var(--ink-muted)]">
            {verb} in the {r.first_edition === r.last_edition ? `${r.first_edition} edition` : `${r.first_edition}–${r.last_edition} editions`}
            {r.sections && `: ${r.sections.slice(0, 6).join(", ")}${r.sections.length > 6 ? ` and ${r.sections.length - 6} more` : ""}`}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** What one public law did: the sections of the U.S. Code whose credit names it, the regulations that name it as their authority, and the rules that change those. */
export function LawEffectsPanel({ law }: { law: string }) {
  const [effects, setEffects] = useState<LawEffects | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const [allParts, setAllParts] = useState(false);

  useEffect(() => {
    let current = true;
    setEffects(null);
    setError(null);
    setAll(false);
    setAllParts(false);
    apiClient
      .getLawEffects(law)
      .then((found) => current && setEffects(found))
      .catch((err) => current && setError(err instanceof Error ? err.message : "What the law changed could not be loaded"));
    return () => {
      current = false;
    };
  }, [law]);

  if (error) return <p className="rounded-lg border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">{error}</p>;
  if (!effects) return <p className="py-10 text-center text-xs text-[var(--ink-muted)]">Loading what Public Law {law} changed...</p>;
  const { sections, regulations, regulations_by_section: bySection, rules, rule_totals: totals } = effects;
  const card = "rounded-lg border border-[var(--border)] bg-[var(--surface)]";
  const empty = "px-4 py-3 text-xs text-[var(--ink-muted)]";

  return (
    <div className="space-y-4">
      <section className={card}>
        <Heading
          text={`Sections of the U.S. Code whose source credit names Public Law ${law} (${fmtNum(sections.length)})`}
          onDownload={sections.length ? () => saveCsv(`law-${law}-code-sections`, sections) : undefined}
        />
        {!sections.length && <p className={empty}>No section of the current U.S. Code names this law in its source credit.</p>}
        <ul className="divide-y divide-[var(--border)] text-xs">
          {(all ? sections : sections.slice(0, FIRST)).map((s) => (
            <li key={`${s.usc_identifier}-${s.role}`} className="flex flex-wrap items-baseline gap-x-3 px-4 py-2">
              <span className="font-mono-id font-semibold">{s.usc_title ? `${s.usc_title} U.S.C. ${s.usc_section}` : s.usc_identifier}</span>
              <span>{s.heading}</span>
              <span className="text-[10px] text-[var(--ink-muted)]">{s.role === "parent_act" ? "added to this law later" : s.statute_page}</span>
            </li>
          ))}
        </ul>
        {sections.length > FIRST && (
          <button type="button" onClick={() => setAll(!all)} className="no-print px-4 py-3 text-xs font-medium text-[var(--accent)] cursor-pointer">
            {all ? `Show the first ${FIRST}` : `Show all ${fmtNum(sections.length)}`}
          </button>
        )}
      </section>

      <section className={card}>
        <Heading text={`Federal regulations that name this law as their authority (${fmtNum(regulations.length)})`} />
        {!regulations.length && <p className={empty}>No part of the regulations names this law itself.</p>}
        <Regulations list={regulations} verb="named" />
      </section>

      {totals.documents > 0 && (
        <section className={card}>
          <Heading
            text={`Rules that change those regulations: ${fmtNum(totals.final_rules)} final, ${fmtNum(totals.documents - totals.final_rules)} proposed${totals.documents > rules.length ? `. Newest ${rules.length}:` : ""}`}
            onDownload={() => saveCsv(`law-${law}-newest-${rules.length}-rules`, rules.map((r) => ({ ...r, parts: r.parts.join("; ") })))}
          />
          <ul className="divide-y divide-[var(--border)] text-xs">
            {rules.map((r) => (
              <li key={`${r.publication_date}-${r.document_number}`} className="px-4 py-2">
                <span className="font-mono-id text-[var(--ink-muted)]">{r.publication_date}</span>{" "}
                {r.html_url && SAFE_URL.test(r.html_url) ? (
                  <a href={r.html_url} target="_blank" rel="noopener noreferrer" className="font-medium text-[var(--accent)] hover:underline">
                    {r.title ?? r.document_number}
                  </a>
                ) : (
                  <span className="font-medium">{r.title ?? r.document_number}</span>
                )}
                <span className="block text-[10px] text-[var(--ink-muted)]">
                  {r.document_type}, {r.parts.join(", ")}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className={card}>
        <Heading
          text={`Federal regulations that cite a section this law created (${fmtNum(bySection.length)})`}
          onDownload={bySection.length ? () => saveCsv(`law-${law}-regulations-by-section`, bySection.map((r) => ({ ...r, sections: r.sections.join("; ") }))) : undefined}
        />
        {!bySection.length && <p className={empty}>No part of the regulations held cites a section this law created.</p>}
        <Regulations list={allParts ? bySection : bySection.slice(0, FIRST)} verb="cited" />
        {bySection.length > FIRST && (
          <button type="button" onClick={() => setAllParts(!allParts)} className="no-print px-4 py-3 text-xs font-medium text-[var(--accent)] cursor-pointer">
            {allParts ? `Show the first ${FIRST}` : `Show all ${fmtNum(bySection.length)}`}
          </button>
        )}
      </section>

      <ul className="list-disc space-y-1 px-8 text-[11px] text-[var(--ink-muted)]">
        {effects.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
    </div>
  );
}
