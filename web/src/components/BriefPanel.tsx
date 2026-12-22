import { useState } from "react";
import { Sparkles, ExternalLink, AlertCircle, Loader2 } from "lucide-react";
import { apiClient, type BriefResponse } from "../api";

interface BriefPanelProps {
  payload: Record<string, unknown>;
  subjectLabel: string;
}

export function BriefPanel({ payload, subjectLabel }: BriefPanelProps) {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<BriefResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleGenerate() {
    setOpen(true);
    setLoading(true);
    setError(null);
    try {
      const resp = await apiClient.generateBrief({
        ...payload,
        question: question.trim() || undefined,
      });
      setResult(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate brief");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="no-print">
      <button
        type="button"
        onClick={() => (open ? setOpen(false) : handleGenerate())}
        className="inline-flex items-center gap-2 rounded-md border border-[var(--accent)] bg-[var(--accent-soft)] px-3 py-1.5 text-xs font-semibold text-[var(--accent)] transition hover:opacity-90 cursor-pointer"
      >
        <Sparkles className="h-3.5 w-3.5" />
        {open ? "Hide AI Brief" : "Generate Cited AI Brief"}
      </button>

      {open && (
        <div className="mt-4 rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-3">
            <div>
              <h3 className="text-sm font-semibold">
                Provider-Neutral Cited Research Brief — {subjectLabel}
              </h3>
              <p className="text-xs text-[var(--ink-muted)]">
                Reads only verified PostgreSQL dossier records. Never computes verdict labels or opaque scores.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Optional focus question..."
                className="w-56 rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs text-[var(--ink)] outline-none focus:border-[var(--accent)]"
              />
              <button
                type="button"
                onClick={handleGenerate}
                disabled={loading}
                className="rounded bg-[var(--accent)] px-3 py-1 text-xs font-semibold text-slate-950 disabled:opacity-50 cursor-pointer"
              >
                {loading ? "Generating..." : "Refresh"}
              </button>
            </div>
          </div>

          {loading && (
            <div className="flex items-center gap-2 py-6 text-sm text-[var(--ink-muted)]">
              <Loader2 className="h-4 w-4 animate-spin text-[var(--accent)]" />
              Synthesizing cited brief from verified warehouse evidence...
            </div>
          )}

          {error && (
            <div className="mt-3 flex items-start gap-2 rounded border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {!loading && result && !result.configured && (
            <div className="mt-3 space-y-2 text-xs">
              <p className="font-medium text-[var(--accent)]">
                Offline Mode: No AI provider is configured (optional).
              </p>
              <p className="text-[var(--ink-muted)]">{result.setup_hint}</p>
              <pre className="overflow-x-auto rounded border border-[var(--border)] bg-[var(--bg)] p-2.5 font-mono-id text-[11px] text-[var(--ink)]">
{`export OPENDISCOURSE_AI_BASE_URL="http://127.0.0.1:11434/v1"  # local Ollama, OpenAI, Gemini, or OpenRouter
export OPENDISCOURSE_AI_MODEL="llama3.1"
# export OPENDISCOURSE_AI_API_KEY="..."  # required for hosted APIs`}
              </pre>
            </div>
          )}

          {!loading && result && result.configured && result.markdown && (
            <div className="mt-3 space-y-3">
              <div className="text-[11px] text-[var(--ink-muted)]">
                Model: <span className="font-mono-id text-[var(--ink)]">{result.model}</span>
              </div>
              <div className="whitespace-pre-wrap rounded border border-[var(--border)] bg-[var(--surface)] p-3 text-sm leading-relaxed">
                {result.markdown}
              </div>
              {result.sources.length > 0 && (
                <div>
                  <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                    Primary Source Links
                  </div>
                  <ul className="space-y-1 text-xs">
                    {result.sources.slice(0, 10).map((url, idx) => (
                      <li key={url}>
                        <a
                          href={url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[var(--link)] hover:underline"
                        >
                          [{idx + 1}] {url} <ExternalLink className="h-3 w-3" />
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
