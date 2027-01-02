import { useEffect, useRef, useState } from "react";
import {
  Search,
  Sun,
  Moon,
  Database,
  User,
  Building2,
  FileText,
  Scale,
  ExternalLink,
  Loader2,
  Settings,
} from "lucide-react";
import { apiClient, fmtNum, fmtUsd, type SearchResponse, type WarehouseStats } from "./api";
import { PersonDossier } from "./components/PersonDossier";
import { OrganizationDossier } from "./components/OrganizationDossier";
import { BillDossier } from "./components/BillDossier";
import { StateBillDossier } from "./components/StateBillDossier";
import { ProgressPage } from "./components/Progress";
import { OpsPage } from "./components/OpsPage";
import { CensusPage, DatasetResults, FigureResults, SeriesPage } from "./components/Figures";
import {
  DatasetBrowserPage,
  DatasetDetailPage,
  DEFAULT_SETTINGS,
  SettingsDrawer,
  type BrowserSettings,
} from "./components/DatasetBrowser";

type Route =
  | { kind: "home" }
  | { kind: "progress" }
  | { kind: "ops" }
  | { kind: "datasets" }
  | { kind: "dataset_detail"; sourceKind: string; id: string }
  | { kind: "person"; namespace: string; externalId: string }
  | { kind: "series"; id: string }
  | { kind: "census"; figure: string; geoId: string | null }
  | { kind: "organization"; namespace: string; externalId: string }
  | { kind: "bill"; congress: string; billType: string; billNumber: string }
  | { kind: "state_bill"; jurisdiction: string; session: string; billType: string; billNumber: string };

function parseRoute(pathname: string): Route {
  const parts = pathname.split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "person" && parts[1] && parts[2]) {
    return { kind: "person", namespace: parts[1], externalId: parts.slice(2).join("/") };
  }
  if (parts[0] === "progress") return { kind: "progress" };
  if (parts[0] === "ops") return { kind: "ops" };
  if (parts[0] === "datasets" && parts[1] && parts[2]) {
    return { kind: "dataset_detail", sourceKind: parts[1], id: parts.slice(2).join("/") };
  }
  if (parts[0] === "datasets") return { kind: "datasets" };
  if (parts[0] === "series" && parts[1]) return { kind: "series", id: parts[1] };
  if (parts[0] === "census" && parts[1]) {
    return { kind: "census", figure: parts[1], geoId: parts[2] || null };
  }
  if (parts[0] === "organization" && parts[1] && parts[2]) {
    return { kind: "organization", namespace: parts[1], externalId: parts.slice(2).join("/") };
  }
  if ((parts[0] === "bill" || parts[0] === "bills") && parts[1] && parts[2] && parts[3]) {
    return { kind: "bill", congress: parts[1], billType: parts[2], billNumber: parts[3] };
  }
  if (parts[0] === "state-bill" && parts[1] && parts[2] && parts[3] && parts[4]) {
    return {
      kind: "state_bill",
      jurisdiction: parts[1],
      session: parts[2],
      billType: parts[3],
      billNumber: parts[4],
    };
  }
  return { kind: "home" };
}

const EXAMPLE_QUERIES = [
  { label: "Nancy Pelosi", q: "Pelosi", type: "person" },
  { label: "American Red Cross", q: "Red Cross", type: "organization" },
  { label: "119th H.R. 1", q: "119 hr 1", type: "bill" },
  { label: "State bill: SD HB 1174", q: "SD HB 1174", type: "bill" },
  { label: "National figures: federal funds rate", q: "federal funds", type: "series" },
  { label: "Census: median household income", q: "median household income", type: "census" },
  { label: "Datasets: medicaid enrollment", q: "medicaid enrollment", type: "datasets" },
  { label: 'Bill clauses: "medicare"', q: "medicare", type: "clause" },
];

export function App() {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settings, setSettings] = useState<BrowserSettings>(() => {
    try {
      const saved = window.localStorage.getItem("od-browser-settings");
      return saved ? { ...DEFAULT_SETTINGS, ...JSON.parse(saved) } : DEFAULT_SETTINGS;
    } catch {
      return DEFAULT_SETTINGS;
    }
  });
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.pathname));
  const [stats, setStats] = useState<WarehouseStats | null>(null);
  const [query, setQuery] = useState("");
  const [entityType, setEntityType] = useState("all");
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    try {
      window.localStorage.setItem("od-browser-settings", JSON.stringify(settings));
    } catch {
      // Ignore storage quota or private-mode restrictions.
    }
  }, [settings]);

  useEffect(() => {
    apiClient.getStats().then(setStats).catch(() => {});
  }, []);

  useEffect(() => {
    const onPop = () => setRoute(parseRoute(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (document.activeElement as HTMLElement | null)?.tagName;
      const isEditable =
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        (document.activeElement as HTMLElement | null)?.isContentEditable;
      if (e.key === "/" && !isEditable) {
        e.preventDefault();
        navigate("/");
        setTimeout(() => inputRef.current?.focus(), 0);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function navigate(path: string) {
    window.history.pushState({}, "", path);
    setRoute(parseRoute(path));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed || ["series", "census", "datasets"].includes(entityType)) {
      setSearching(false);
      setResults(null);
      setSearchError(null);
      return;
    }
    const timer = window.setTimeout(() => {
      setSearching(true);
      setSearchError(null);
      apiClient
        .search(trimmed, entityType, 25)
        .then(setResults)
        .catch((err) => setSearchError(err instanceof Error ? err.message : "Search failed"))
        .finally(() => setSearching(false));
    }, 240);
    return () => window.clearTimeout(timer);
  }, [query, entityType]);

  const counts = stats?.counts || {};

  return (
    <div className="min-h-screen">
      {/* Masthead */}
      <header className="no-print sticky top-0 z-20 border-b border-[var(--border)] bg-[var(--bg)]/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <button
            type="button"
            onClick={() => navigate("/")}
            className="flex items-center gap-2.5 text-left cursor-pointer"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded border border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]">
              <Database className="h-4 w-4" />
            </span>
            <div>
              <div className="font-editorial text-lg font-bold leading-none tracking-tight">
                OpenDiscourse
              </div>
              <div className="text-[10px] font-semibold uppercase tracking-widest text-[var(--ink-muted)]">
                Public-Policy Investigative Warehouse
              </div>
            </div>
          </button>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => navigate("/datasets")}
              className="text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
            >
              Datasets
            </button>
            <button
              type="button"
              onClick={() => navigate("/progress")}
              className="text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
            >
              What is loaded
            </button>
            <button
              type="button"
              onClick={() => navigate("/ops")}
              className="text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
            >
              Ops
            </button>
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className="inline-flex items-center gap-1 text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
              title="Browser settings"
            >
              <Settings className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Settings</span>
            </button>
            <a
              href="/docs"
              target="_blank"
              rel="noreferrer"
              className="hidden text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] sm:inline"
            >
              Read-Only API Docs
            </a>
            <button
              type="button"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer"
              title="Toggle dark/light theme"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">{theme === "dark" ? "Light" : "Dark"}</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8">
        {route.kind === "person" && (
          <PersonDossier
            namespace={route.namespace}
            externalId={route.externalId}
            onBack={() => navigate("/")}
            onOpenBill={(c, t, n) => navigate(`/bill/${c}/${t}/${n}`)}
            onOpenStateBill={(j, s, t, n) =>
              navigate(
                `/state-bill/${encodeURIComponent(j)}/${encodeURIComponent(s)}/${encodeURIComponent(t)}/${encodeURIComponent(n)}`
              )
            }
          />
        )}

        {route.kind === "organization" && (
          <OrganizationDossier
            namespace={route.namespace}
            externalId={route.externalId}
            onBack={() => navigate("/")}
            onOpenBill={(c, t, n) => navigate(`/bill/${c}/${t}/${n}`)}
          />
        )}

        {route.kind === "bill" && (
          <BillDossier
            congress={route.congress}
            billType={route.billType}
            billNumber={route.billNumber}
            highlightCitations={settings.highlightCitations}
            onBack={() => navigate("/")}
            onOpenPerson={(ns, id) => navigate(`/person/${encodeURIComponent(ns)}/${encodeURIComponent(id)}`)}
          />
        )}

        {route.kind === "state_bill" && (
          <StateBillDossier
            jurisdiction={route.jurisdiction}
            session={route.session}
            billType={route.billType}
            billNumber={route.billNumber}
            onBack={() => navigate("/")}
            onOpenPerson={(ns, id) => navigate(`/person/${encodeURIComponent(ns)}/${encodeURIComponent(id)}`)}
          />
        )}

        {route.kind === "progress" && <ProgressPage onBack={() => navigate("/")} />}

        {route.kind === "ops" && <OpsPage onBack={() => navigate("/")} />}

        {route.kind === "datasets" && (
          <DatasetBrowserPage
            settings={settings}
            onBack={() => navigate("/")}
            onOpenDetail={(sourceKind, id) =>
              navigate(`/datasets/${encodeURIComponent(sourceKind)}/${encodeURIComponent(id)}`)
            }
          />
        )}

        {route.kind === "dataset_detail" && (
          <DatasetDetailPage
            kind={route.sourceKind}
            id={route.id}
            settings={settings}
            onBack={() => navigate("/datasets")}
          />
        )}

        {route.kind === "series" && <SeriesPage key={route.id} id={route.id} onBack={() => navigate("/")} />}

        {route.kind === "census" && (
          <CensusPage key={route.figure} figure={route.figure} geoId={route.geoId} onBack={() => navigate("/")} navigate={navigate} />
        )}

        {route.kind === "home" && (
          <div className="space-y-8">
            {/* Hero Search Section */}
            <section className="mx-auto max-w-3xl pt-4 text-center">
              <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1 text-[11px] font-medium text-[var(--ink-muted)]">
                <span className="h-2 w-2 rounded-full bg-emerald-400" />
                Local Read-Only PostgreSQL Warehouse · Zero Name-Matching Joins · Primary Sources
              </div>
              <h1 className="font-editorial text-4xl font-bold tracking-tight sm:text-5xl">
                Follow the bills, votes, money, and organizations.
              </h1>
              <p className="mt-3 text-sm text-[var(--ink-muted)]">
                Search politicians, nonprofits, lobbyists, federal grants, bills, and 943K+ statutory clauses — linked strictly by official government identifiers.
              </p>

              {/* Unified Search Bar */}
              <div className="relative mt-6">
                <Search className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-[var(--ink-muted)]" />
                <input
                  ref={inputRef}
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={
                    entityType === "series"
                      ? "Search national figures: federal funds, real gdp, customs..."
                      : entityType === "census"
                        ? "Search Census figures: median rent, speak spanish, B19013..."
                        : entityType === "datasets"
                          ? "Search datasets, ours and those agencies publish: medicaid enrollment..."
                          : "Search a politician, organization, bill (e.g. H.R. 1), or statutory phrase..."
                  }
                  className="w-full rounded-xl border border-[var(--border)] bg-[var(--surface)] py-4 pl-12 pr-16 text-base text-[var(--ink)] shadow-lg outline-none transition focus:border-[var(--accent)]"
                  autoFocus
                />
                <kbd className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 rounded border border-[var(--border)] bg-[var(--surface-elevated)] px-2 py-0.5 font-mono-id text-xs text-[var(--ink-muted)]">
                  /
                </kbd>
              </div>

              {/* Entity Filter Pills */}
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {[
                  ["all", "All Records"],
                  ["person", "Politicians"],
                  ["organization", "Organizations"],
                  ["bill", "Bills"],
                  ["clause", "Bill Clauses"],
                  ["series", "National Figures"],
                  ["census", "Census Figures"],
                  ["datasets", "Datasets"],
                ].map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    onClick={() => setEntityType(value)}
                    className={`rounded-full border px-3.5 py-1 text-xs font-semibold transition cursor-pointer ${
                      entityType === value
                        ? "border-[var(--accent)] bg-[var(--accent)] text-slate-950"
                        : "border-[var(--border)] bg-[var(--surface)] text-[var(--ink-muted)] hover:text-[var(--ink)]"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {/* Example Queries */}
              {!query.trim() && (
                <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-xs text-[var(--ink-muted)]">
                  <span>Try:</span>
                  {EXAMPLE_QUERIES.map((ex) => (
                    <button
                      key={ex.label}
                      type="button"
                      onClick={() => {
                        setEntityType(ex.type);
                        setQuery(ex.q);
                      }}
                      className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-[var(--ink)] hover:border-[var(--accent)] cursor-pointer"
                    >
                      {ex.label}
                    </button>
                  ))}
                </div>
              )}
            </section>

            {/* Live Warehouse Coverage Strip */}
            {!query.trim() && (
              <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                {[
                  ["Politicians & People", fmtNum(counts.people_count)],
                  ["Organizations (990/LDA/UEI)", fmtNum(counts.organizations_count)],
                  ["Federal & State Bills", fmtNum(counts.bills_count)],
                  ["Roll-Call Votes", fmtNum(counts.member_votes_estimate)],
                  ["FEC Receipts (1980–2026)", fmtUsd(counts.campaign_finance_total_receipts)],
                  ["GovInfo Bill Clauses", fmtNum(counts.bill_clauses_estimate)],
                ].map(([label, val]) => (
                  <div
                    key={label}
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 text-center"
                  >
                    <div className="font-mono-id text-xl font-bold text-[var(--accent)]">{val}</div>
                    <div className="mt-1 text-[11px] text-[var(--ink-muted)]">{label}</div>
                  </div>
                ))}
              </section>
            )}

            {query.trim() && entityType === "datasets" && <DatasetResults query={query.trim()} />}
            {query.trim() && (entityType === "series" || entityType === "census") && (
              <FigureResults kind={entityType} query={query.trim()} navigate={navigate} />
            )}

            {/* Search Status & Results */}
            {searching && (
              <div className="flex items-center justify-center gap-2 py-8 text-sm text-[var(--ink-muted)]">
                <Loader2 className="h-4 w-4 animate-spin text-[var(--accent)]" />
                Searching PostgreSQL warehouse...
              </div>
            )}

            {searchError && (
              <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-300">
                {searchError}
              </div>
            )}

            {!searching && results && (
              <div className="space-y-6">
                <div className="text-xs text-[var(--ink-muted)]">
                  Showing <strong className="text-[var(--ink)]">{results.total_results}</strong> canonical matches for{" "}
                  <span className="font-mono-id text-[var(--accent)]">"{results.query}"</span>
                </div>

                {results.people.length > 0 && (
                  <section className="space-y-2">
                    <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      <User className="h-3.5 w-3.5 text-[var(--accent)]" /> Politicians ({results.people.length})
                    </h2>
                    <div className="grid gap-2.5 sm:grid-cols-2">
                      {results.people.map((p) => (
                        <button
                          key={p.person_id}
                          type="button"
                          onClick={() =>
                            navigate(
                              `/person/${encodeURIComponent(p.primary_namespace)}/${encodeURIComponent(p.primary_external_id)}`
                            )
                          }
                          className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 text-left transition hover:border-[var(--accent)] cursor-pointer"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="font-editorial text-lg font-bold">{p.full_name}</div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              {p.state_jurisdiction && (
                                <span className="rounded bg-sky-500/20 px-1.5 py-0.5 font-mono-id text-[10px] font-semibold uppercase text-sky-300">
                                  STATE:{p.state_jurisdiction}
                                </span>
                              )}
                              <span className="font-mono-id rounded bg-[var(--surface-elevated)] px-2 py-0.5 text-[11px] text-[var(--link)]">
                                {p.primary_namespace}:{p.primary_external_id}
                              </span>
                            </div>
                          </div>
                          <div className="mt-2 flex flex-wrap gap-3 font-mono-id text-xs text-[var(--ink-muted)]">
                            {p.fec_total_receipts !== null && p.fec_total_receipts !== undefined && (
                              <span>Receipts: {fmtUsd(p.fec_total_receipts)}</span>
                            )}
                            <span>
                              Votes: {fmtNum(p.career_recorded_votes ?? p.state_recorded_votes)}
                            </span>
                            {p.career_bills_sponsored !== null && p.career_bills_sponsored !== undefined && (
                              <span>Sponsored: {fmtNum(p.career_bills_sponsored)}</span>
                            )}
                          </div>
                        </button>
                      ))}
                    </div>
                  </section>
                )}

                {results.organizations.length > 0 && (
                  <section className="space-y-2">
                    <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      <Building2 className="h-3.5 w-3.5 text-[var(--accent)]" /> Organizations ({results.organizations.length})
                    </h2>
                    <div className="grid gap-2.5 sm:grid-cols-2">
                      {results.organizations.map((o) => (
                        <button
                          key={o.organization_id}
                          type="button"
                          onClick={() =>
                            navigate(
                              `/organization/${encodeURIComponent(o.primary_namespace)}/${encodeURIComponent(o.primary_external_id)}`
                            )
                          }
                          className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 text-left transition hover:border-[var(--accent)] cursor-pointer"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="font-semibold">{o.organization_name}</div>
                            <span className="font-mono-id shrink-0 rounded bg-[var(--surface-elevated)] px-2 py-0.5 text-[11px] text-[var(--link)]">
                              {o.primary_namespace}:{o.primary_external_id}
                            </span>
                          </div>
                          <div className="mt-1 text-xs uppercase text-[var(--ink-muted)]">{o.organization_type}</div>
                        </button>
                      ))}
                    </div>
                  </section>
                )}

                {results.bills.length > 0 && (
                  <section className="space-y-2">
                    <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      <Scale className="h-3.5 w-3.5 text-[var(--accent)]" /> Bills ({results.bills.length})
                    </h2>
                    <div className="space-y-2">
                      {results.bills.map((b) => (
                        <button
                          key={b.bill_id}
                          type="button"
                          onClick={() =>
                            b.jurisdiction === "us"
                              ? navigate(`/bill/${b.legislative_session}/${b.bill_type}/${b.bill_number}`)
                              : navigate(
                                  `/state-bill/${encodeURIComponent(b.jurisdiction)}/${encodeURIComponent(b.legislative_session)}/${encodeURIComponent(b.bill_type)}/${encodeURIComponent(b.bill_number)}`
                                )
                          }
                          className="block w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 text-left transition hover:border-[var(--accent)] cursor-pointer"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="flex items-center gap-2 font-mono-id text-xs font-semibold text-[var(--accent)]">
                              <span
                                className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                                  b.jurisdiction === "us"
                                    ? "bg-amber-500/20 text-amber-300"
                                    : "bg-sky-500/20 text-sky-300"
                                }`}
                              >
                                {b.jurisdiction === "us" ? "FEDERAL" : `STATE · ${b.jurisdiction.toUpperCase()}`}
                              </span>
                              {b.legislative_session} {b.bill_type.toUpperCase()} {b.bill_number}
                            </span>
                            <span className="font-mono-id text-xs text-[var(--ink-muted)]">
                              {b.latest_action_date || b.introduced_date || "—"}
                            </span>
                          </div>
                          <div className="mt-1 font-medium">{b.title || "Untitled"}</div>
                        </button>
                      ))}
                    </div>
                  </section>
                )}

                {results.clauses.length > 0 && (
                  <section className="space-y-2">
                    <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      <FileText className="h-3.5 w-3.5 text-[var(--accent)]" /> Bill Clauses ({results.clauses.length})
                    </h2>
                    <div className="space-y-2">
                      {results.clauses.map((c) => (
                        <article key={c.chunk_id} className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                            <button
                              type="button"
                              onClick={() =>
                                c.congress && c.bill_type && c.bill_number
                                  ? navigate(`/bill/${c.congress}/${c.bill_type}/${c.bill_number}`)
                                  : undefined
                              }
                              className="font-mono-id font-semibold text-[var(--accent)] hover:underline cursor-pointer"
                            >
                              {c.congress}th {String(c.bill_type || "").toUpperCase()} {c.bill_number}
                              {c.section_number ? ` · Sec. ${c.section_number}` : ""}
                            </button>
                            {c.canonical_url && (
                              <a
                                href={c.canonical_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 text-[var(--link)] hover:underline"
                              >
                                GovInfo <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                          </div>
                          <p
                            className="mt-2 text-xs leading-relaxed text-[var(--ink-muted)]"
                            dangerouslySetInnerHTML={{ __html: c.excerpt }}
                          />
                        </article>
                      ))}
                    </div>
                  </section>
                )}

                {results.known_gaps.length > 0 && (
                  <section className="rounded-lg border border-[var(--border)] p-4 text-xs leading-relaxed text-[var(--ink-muted)]">
                    <h2 className="font-semibold text-[var(--ink)]">Not found? It may be one we do not have yet</h2>
                    {results.known_gaps.map((gap) => (
                      <p key={gap} className="mt-1">
                        {gap}
                      </p>
                    ))}
                  </section>
                )}
              </div>
            )}
          </div>
        )}
      </main>
      <SettingsDrawer
        open={settingsOpen}
        settings={settings}
        onChange={setSettings}
        onClose={() => setSettingsOpen(false)}
        onNavigate={navigate}
      />
    </div>
  );
}

export default App;
