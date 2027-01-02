import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { apiClient, type LegalToken } from "../api";

const TONE: Record<string, string> = {
  usc: "border-b border-sky-400/70 text-sky-300 hover:bg-sky-400/10",
  cfr: "border-b border-violet-400/70 text-violet-300 hover:bg-violet-400/10",
  public_law: "border-b border-amber-400/70 text-amber-300 hover:bg-amber-400/10",
  bill: "border-b border-emerald-400/70 text-emerald-300 hover:bg-emerald-400/10",
};

/**
 * Renders legal prose with Wikipedia-style highlighted citations (`U.S.C.`,
 * `C.F.R.`, `Pub. L.`, and federal bills) using the shared backend tokenizer.
 * Hovering or focusing any citation displays a definition tooltip and link.
 */
export function LegalText({
  text,
  congress,
  enabled = true,
  className = "",
}: {
  text: string;
  congress?: number | null;
  enabled?: boolean;
  className?: string;
}) {
  const [tokens, setTokens] = useState<LegalToken[] | null>(null);

  useEffect(() => {
    let active = true;
    if (!text || !enabled) {
      setTokens([]);
      return;
    }
    apiClient
      .tokenizeLegalText(text, congress ?? undefined)
      .then((res) => {
        if (active) setTokens(res.tokens);
      })
      .catch(() => {
        // Fall back gracefully to plain unlinked text if the endpoint is unreachable.
        if (active) setTokens([{ kind: "text", text }]);
      });
    return () => {
      active = false;
    };
  }, [text, congress, enabled]);

  if (!enabled || !tokens) {
    return <span className={className}>{text}</span>;
  }

  return (
    <span className={className}>
      {tokens.map((tok, idx) => {
        if (tok.kind === "text") {
          return <span key={idx}>{tok.text}</span>;
        }
        const style = TONE[tok.kind] || "border-b border-[var(--accent)] text-[var(--accent)]";
        const targetHref = tok.external_url || tok.href;
        return (
          <span key={idx} className="group relative inline-block">
            {targetHref ? (
              <a
                href={targetHref}
                target={tok.external_url ? "_blank" : undefined}
                rel={tok.external_url ? "noreferrer" : undefined}
                className={`rounded-xs px-0.5 transition ${style}`}
              >
                {tok.text}
              </a>
            ) : (
              <span tabIndex={0} className={`cursor-help rounded-xs px-0.5 transition ${style}`}>
                {tok.text}
              </span>
            )}
            <span
              role="tooltip"
              className="pointer-events-none invisible absolute bottom-full left-1/2 z-30 mb-1.5 w-64 -translate-x-1/2 rounded-md border border-[var(--border)] bg-[var(--bg)] p-2.5 text-left text-[11px] leading-snug text-[var(--ink)] opacity-0 shadow-xl transition group-hover:pointer-events-auto group-hover:visible group-hover:opacity-100 group-focus-within:visible group-focus-within:opacity-100"
            >
              <div className="flex items-center justify-between gap-2 font-semibold text-[var(--accent)]">
                <span>{tok.label || tok.kind}</span>
                {tok.canonical_key && <span className="font-mono-id text-[10px] text-[var(--ink-muted)]">{tok.canonical_key}</span>}
              </div>
              {tok.tooltip && <div className="mt-1 text-[var(--ink-muted)]">{tok.tooltip}</div>}
              {targetHref && (
                <div className="mt-1.5 inline-flex items-center gap-1 text-[var(--link)]">
                  Open source <ExternalLink className="h-3 w-3" />
                </div>
              )}
            </span>
          </span>
        );
      })}
    </span>
  );
}
