import { useEffect, useState, type ReactNode } from "react";
import { ArrowLeft, Download, ExternalLink } from "lucide-react";
import {
  apiClient,
  fmtExact,
  saveCsv,
  type CensusComparison,
  type CensusFigureFound,
  type CensusHistory,
  type CensusPlace,
  type CensusYear,
  type PublishedDataset,
  type SeriesInfo,
  type SeriesValues,
  type SourceFile,
} from "../api";
import { LineChart, type ChartPoint } from "./LineChart";

const CARD = "rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4";
const FIELD = "rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-sm text-[var(--ink)]";
const HEAD = "px-3 py-2 text-xs font-semibold text-[var(--ink-muted)]";
const LEVELS = [
  ["state", "States"],
  ["county", "Counties"],
  ["city", "Cities and towns"],
  ["metro", "Metro areas"],
  ["congressional-district", "Congressional districts"],
  ["zip", "ZIP areas"],
  ["school-district", "School districts"],
  ["tract", "Census tracts"],
];

/** Load something again whenever `key` changes; a slow older answer never replaces a newer one. */
function useLoaded<T>(key: string, load: () => Promise<T>): { data: T | null; error: string | null; loading: boolean } {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({ data: null, error: null, loading: true });
  useEffect(() => {
    let current = true;
    setState((old) => ({ ...old, error: null, loading: true }));
    load()
      .then((data) => current && setState({ data, error: null, loading: false }))
      .catch((err) => current && setState({ data: null, error: err instanceof Error ? err.message : "The request failed", loading: false }));
    return () => {
      current = false;
    };
    // `key` names everything that `load` depends on.
  }, [key]);
  return state;
}

function useSettled(text: string): string {
  const [settled, setSettled] = useState(text);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(text), 300);
    return () => window.clearTimeout(timer);
  }, [text]);
  return settled;
}

function Problem({ text }: { text: string }) {
  return <div className="rounded-lg border border-[var(--oppose)] bg-[var(--surface)] p-4 text-sm text-[var(--ink)]">{text}</div>;
}

function Back({ onBack, onSave }: { onBack: () => void; onSave?: () => void }) {
  return (
    <div className="no-print flex items-center justify-between">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 text-sm text-[var(--ink-muted)] hover:text-[var(--ink)] cursor-pointer">
        <ArrowLeft className="h-4 w-4" /> Back to search
      </button>
      {onSave && (
        <button type="button" onClick={onSave} className={`${FIELD} inline-flex items-center gap-1.5 hover:border-[var(--accent)] cursor-pointer`}>
          <Download className="h-4 w-4" /> Download CSV
        </button>
      )}
    </div>
  );
}

function Heading({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <header>
      <div className="font-mono-id text-xs text-[var(--ink-muted)]">{id}</div>
      <h1 className="font-editorial mt-1 text-3xl font-bold">{title}</h1>
      <div className="mt-2 space-y-1 text-sm text-[var(--ink-muted)]">{children}</div>
    </header>
  );
}

function Sources({ files }: { files: SourceFile[] }) {
  const unique = [...new Map(files.map((f) => [f.remote_url, f])).values()];
  if (!unique.length) return null;
  return (
    <section className="text-xs text-[var(--ink-muted)]">
      <h2 className="mb-1 font-semibold">Read from the publisher's files</h2>
      <ul className="space-y-1">
        {unique.map((f) => (
          <li key={f.remote_url} className="break-all">
            <a href={f.remote_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[var(--link)] hover:underline">
              {f.remote_url} <ExternalLink className="h-3 w-3 shrink-0" />
            </a>
            {f.downloaded_at && ` · downloaded ${f.downloaded_at.slice(0, 10)}`}
          </li>
        ))}
      </ul>
    </section>
  );
}

function decimalYear(day: string): number {
  const [year, month, date] = day.split("-").map(Number);
  return year + (month - 1) / 12 + (date - 1) / 365;
}

/** An address from an agency's list, only when it is an ordinary web address. */
function webAddress(d: PublishedDataset): string | null {
  return [d.page_url, ...(d.file_urls || [])].find((url) => url && /^https?:\/\//i.test(url)) || null;
}

export function DatasetResults({ query }: { query: string }) {
  const settled = useSettled(query);
  const { data, error, loading } = useLoaded(settled, () => apiClient.findDatasets(settled));
  if (error) return <Problem text={error} />;
  if (!data) return <p className="py-8 text-center text-sm text-[var(--ink-muted)]">Searching...</p>;
  const title = "text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)]";
  return (
    <div className={`space-y-6 ${loading ? "opacity-60" : ""}`}>
      <section className="space-y-2">
        <h2 className={title}>Held or planned here</h2>
        {!data.held && <p className="text-sm text-[var(--ink-muted)]">This installation has no list of our datasets. Run the website from the project folder to see them.</p>}
        {data.held?.length === 0 && <p className="text-sm text-[var(--ink-muted)]">Nothing we hold or plan has all the words of "{data.query}".</p>}
        {data.held?.map((d) => (
          <div key={d.id} className={CARD}>
            <div className="font-medium">{d.title}</div>
            <div className="mt-1 text-xs text-[var(--ink-muted)]"><span className="font-mono-id">{d.id}</span> · {d.state_means}</div>
            {d.tables.length > 0 && <div className="font-mono-id mt-1 text-xs text-[var(--ink-muted)]">{d.tables.join(", ")}</div>}
          </div>
        ))}
      </section>
      <section className="space-y-2">
        <h2 className={title}>Published by federal agencies</h2>
        <p className="text-sm text-[var(--ink-muted)]">
          {data.listed === 0
            ? "The agencies' lists are not loaded yet. Load them with: research-db load-dataset-lists"
            : `${data.datasets.length} of ${data.found.toLocaleString()} matches in ${data.listed.toLocaleString()} datasets. We may hold some of them already. Check a match at the publisher before you use it.`}
        </p>
        {data.datasets.map((d) => {
          const address = webAddress(d);
          return (
            <div key={`${d.catalog}|${d.record_key}`} className={CARD}>
              {address ? (
                <a href={address} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-[var(--link)] hover:underline">
                  {d.title} <ExternalLink className="h-3 w-3 shrink-0" />
                </a>
              ) : (
                <div className="font-medium">{d.title}</div>
              )}
              <div className="mt-1 text-xs text-[var(--ink-muted)]">
                {d.catalog}{d.publisher && ` · ${d.publisher}`} · changed {d.modified || "unknown"}
                {d.years && ` · covers ${d.years}`}
                {!!d.formats?.length && ` · ${d.formats.join(", ")}`}
              </div>
              {!!d.join_keys?.length && <div className="mt-1 text-xs text-[var(--ink-muted)]">Mentions: {d.join_keys.join(", ")}</div>}
            </div>
          );
        })}
      </section>
    </div>
  );
}

export function FigureResults({ kind, query, navigate }: { kind: "series" | "census"; query: string; navigate: (path: string) => void }) {
  const settled = useSettled(query);
  const { data, error, loading } = useLoaded(`${kind}|${settled}`, async (): Promise<{ kind: string; series: SeriesInfo[]; figures: CensusFigureFound[] }> =>
    kind === "series"
      ? { kind, series: (await apiClient.findSeries(settled)).series, figures: [] }
      : { kind, series: [], figures: (await apiClient.findCensusFigures(settled)).figures }
  );
  if (error) return <Problem text={error} />;
  if (!data || data.kind !== kind) return <p className="py-8 text-center text-sm text-[var(--ink-muted)]">Searching...</p>;
  if (!data.series.length && !data.figures.length) {
    return <p className="py-8 text-center text-sm text-[var(--ink-muted)]">{loading ? "Searching..." : `Nothing has all the words of "${settled}". Try fewer words.`}</p>;
  }
  const row = `${CARD} block w-full text-left transition hover:border-[var(--accent)] cursor-pointer`;
  return (
    <div className={`space-y-2 ${loading ? "opacity-60" : ""}`}>
      {data.series.map((s) => (
        <button key={s.id} type="button" onClick={() => navigate(`/series/${encodeURIComponent(s.id)}`)} className={row}>
          <div className="font-medium">{s.title}</div>
          <div className="mt-1 text-xs text-[var(--ink-muted)]">
            {s.frequency} · {s.unit} · {s.first_period?.slice(0, 4)} to {s.last_period?.slice(0, 4)}
            {s.detail && ` · ${s.detail}`}
          </div>
          <div className="mt-1 text-xs text-[var(--ink-muted)]">{s.publisher}</div>
        </button>
      ))}
      {data.figures.map((f) => (
        <button key={f.id} type="button" onClick={() => navigate(`/census/${f.id}`)} className={row}>
          <div className="font-medium">{f.label}</div>
          <div className="mt-1 text-xs text-[var(--ink-muted)]">
            {f.table} · counts {f.universe?.toLowerCase() || "not stated"}
          </div>
          <div className="font-mono-id mt-1 text-xs text-[var(--ink-muted)]">{f.id}</div>
        </button>
      ))}
    </div>
  );
}

/** Longest step between two values that still belong to one line, by the publisher's word for the frequency. */
function longestStep(frequency: string): number {
  if (/annual/i.test(frequency)) return 1.1;
  if (/quarter/i.test(frequency)) return 0.3;
  if (/month/i.test(frequency)) return 0.12;
  return 0.06;
}

export function SeriesPage({ id, onBack }: { id: string; onBack: () => void }) {
  const { data, error } = useLoaded<SeriesValues>(id, () => apiClient.getSeries(id));
  const [rows, setRows] = useState(50);
  if (error) return <div className="space-y-4"><Back onBack={onBack} /><Problem text={error} /></div>;
  if (!data) return <p className="py-16 text-center text-sm text-[var(--ink-muted)]">Loading the series...</p>;
  const { series, values } = data;
  const points: ChartPoint[] = [...values].reverse().map((v) => ({ x: decimalYear(v.period), label: v.period, value: v.amount }));
  return (
    <div className="space-y-6">
      <Back onBack={onBack} onSave={() => saveCsv(id, values.map((v) => ({ ...v })))} />
      <Heading id={series.id} title={series.title}>
        <p>{series.frequency} · {series.unit}{series.detail && ` · ${series.detail}`}</p>
        <p>{series.publisher}</p>
      </Heading>
      <section className={CARD}>
        <LineChart points={points} title={series.title} format={fmtExact} maxStep={longestStep(series.frequency)} />
      </section>
      {data.more && <p className="text-sm text-[var(--ink-muted)]">This page holds the newest {values.length.toLocaleString()} values; older ones exist.</p>}
      <section className={`${CARD} overflow-x-auto`}>
        <table className="w-full text-sm">
          <thead>
            <tr><th className={`${HEAD} text-left`}>Period</th><th className={`${HEAD} text-right`}>{series.unit}</th></tr>
          </thead>
          <tbody>
            {values.slice(0, rows).map((v) => (
              <tr key={v.period} className="border-t border-[var(--border)]">
                <td className="px-3 py-1.5">{v.period}</td>
                <td className="px-3 py-1.5 text-right tabular-nums">{v.amount === null ? <span className="text-[var(--ink-muted)]">no figure{v.status && ` (${v.status})`}</span> : fmtExact(v.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows < values.length && (
          <button type="button" onClick={() => setRows((n) => n + 200)} className="w-full border-t border-[var(--border)] py-2 text-sm text-[var(--link)] hover:underline cursor-pointer">
            Show more of {values.length.toLocaleString()} values
          </button>
        )}
      </section>
      <Sources files={data.files} />
    </div>
  );
}

function PlaceSearch({ onPick }: { onPick: (place: CensusPlace) => void }) {
  const [text, setText] = useState("");
  const settled = useSettled(text.trim());
  const { data, error } = useLoaded<{ places: CensusPlace[] }>(settled, () =>
    settled.length > 1 ? apiClient.findCensusPlaces(settled) : Promise.resolve({ places: [] })
  );
  return (
    <div className="no-print">
      <label className="text-sm font-medium" htmlFor="census-place">Follow one place over the years</label>
      <input id="census-place" value={text} onChange={(e) => setText(e.target.value)} placeholder="Fairfax County, 22030, Congressional District 10 Virginia..." className={`${FIELD} mt-1 block w-full`} />
      {error && <p className="mt-2 text-sm">{error}</p>}
      {settled.length > 1 && text.trim() && data && (
        <ul className="mt-2 divide-y divide-[var(--border)] rounded-md border border-[var(--border)] bg-[var(--surface)]">
          {data.places.map((p) => (
            <li key={p.geo_id}>
              <button type="button" onClick={() => { setText(""); onPick(p); }} className="flex w-full items-baseline justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-[var(--surface-elevated)] cursor-pointer">
                <span>{p.name}</span><span className="shrink-0 text-xs text-[var(--ink-muted)]">{p.kind.replace(/-/g, " ")}</span>
              </button>
            </li>
          ))}
          {!data.places.length && <li className="px-3 py-2 text-sm text-[var(--ink-muted)]">No such place.</li>}
        </ul>
      )}
    </div>
  );
}

function Years({ title, rows, explanation }: { title: string; rows: CensusYear[]; explanation: string }) {
  if (!rows.length) return null;
  return (
    <section className={`${CARD} min-w-0 space-y-3`}>
      <div>
        <h2 className="font-semibold">{title}</h2>
        <p className="text-xs text-[var(--ink-muted)]">{explanation}</p>
      </div>
      {rows.filter((r) => r.estimate !== null).length > 1 && <LineChart title={title} format={fmtExact} maxStep={1.1} height={220} points={rows.map((r) => ({ x: r.year, label: String(r.year), value: r.estimate, margin: r.margin }))} />}
      <table className="w-full text-sm">
        <thead>
          <tr><th className={`${HEAD} text-left`}>Year</th><th className={`${HEAD} text-right`}>Estimate</th><th className={`${HEAD} text-right`}>Margin of error</th></tr>
        </thead>
        <tbody>
          {[...rows].reverse().map((r) => (
            <tr key={r.year} className="border-t border-[var(--border)] align-top">
              <td className="px-3 py-1.5">
                {r.year}
                {(r.note || r.other_label) && (
                  <div className="text-xs text-[var(--ink-muted)]">{r.note}{r.note && r.other_label && "; "}{r.other_label && `this line then read: ${r.other_label}`}</div>
                )}
              </td>
              <td className="px-3 py-1.5 text-right tabular-nums">{fmtExact(r.estimate)}</td>
              <td className="px-3 py-1.5 text-right tabular-nums">{r.margin === null ? "—" : `± ${fmtExact(r.margin)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function History({ figure, geoId, onBack, children }: { figure: string; geoId: string; onBack: () => void; children: ReactNode }) {
  const { data, error } = useLoaded<CensusHistory>(`${figure}|${geoId}`, () => apiClient.getCensusHistory(figure, geoId));
  if (error) return <div className="space-y-4"><Back onBack={onBack} /><Problem text={error} />{children}</div>;
  if (!data) return <p className="py-16 text-center text-sm text-[var(--ink-muted)]">Loading the years...</p>;
  const all = [...data.one_year.map((r) => ({ years_covered: 1, ...r })), ...data.five_year.map((r) => ({ years_covered: 5, ...r }))];
  return (
    <div className="space-y-6">
      <Back onBack={onBack} onSave={() => saveCsv(`${figure}_${geoId}`, all)} />
      <Heading id={`${data.figure.id} · ${data.place.geo_id}`} title={data.place.name || data.place.geo_id}>
        <p>{data.figure.label}</p>
        <p>Counts {data.figure.universe?.toLowerCase() || "not stated"}{data.note && `; ${data.note}`}</p>
      </Heading>
      {children}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Years title="Single years" rows={data.one_year} explanation="For places of 65,000 people or more. Fresher, with a wider margin of error." />
        <Years title="Five-year averages" rows={data.five_year} explanation="The five years that end with the year shown. Not comparable with a single year." />
      </div>
      <Sources files={data.files} />
    </div>
  );
}

function Comparison({ figure, onBack, onPick, children }: { figure: string; onBack: () => void; onPick: (geoId: string) => void; children: ReactNode }) {
  const [level, setLevel] = useState("county");
  const [window, setWindow] = useState(5);
  const [lowest, setLowest] = useState(false);
  const { data, error, loading } = useLoaded<CensusComparison>(`${figure}|${level}|${window}|${lowest}`, () => apiClient.compareCensusPlaces(figure, level, window, lowest));
  return (
    <div className="space-y-6">
      <Back onBack={onBack} onSave={data ? () => saveCsv(`${figure}_${level}_${data.year}`, data.places.map((p) => ({ ...p }))) : undefined} />
      <Heading id={figure} title={data?.figure.label || figure}>
        {data && <p>{data.figure.table} · counts {data.figure.universe?.toLowerCase() || "not stated"}</p>}
      </Heading>
      {children}
      <div className="no-print flex flex-wrap items-center gap-3 text-sm">
        <label>Compare{" "}
          <select value={level} onChange={(e) => setLevel(e.target.value)} className={FIELD}>
            {LEVELS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label>in{" "}
          <select value={window} onChange={(e) => setWindow(Number(e.target.value))} className={FIELD}>
            <option value={5}>five-year averages (all places)</option>
            <option value={1}>a single year (65,000 people or more)</option>
          </select>
        </label>
        <label>from the{" "}
          <select value={lowest ? "low" : "high"} onChange={(e) => setLowest(e.target.value === "low")} className={FIELD}>
            <option value="high">highest</option>
            <option value="low">lowest</option>
          </select>
        </label>
      </div>
      {error && <Problem text={error} />}
      {!data && !error && <p className="py-8 text-center text-sm text-[var(--ink-muted)]">Reading every place...</p>}
      {data && (
        <section className={`${CARD} overflow-x-auto ${loading ? "opacity-60" : ""}`}>
          <p className="px-3 py-2 text-xs text-[var(--ink-muted)]">
            {data.years_covered === 5 ? `Average of ${data.year - 4} to ${data.year}` : data.year}: {data.places_with_a_figure.toLocaleString()} places have a figure,{" "}
            {data.places_without_a_figure.toLocaleString()} have none.{data.more && ` The first ${data.places.length} are shown.`} Two places whose margins overlap may not really differ.
          </p>
          <table className="w-full text-sm">
            <thead>
              <tr><th className={`${HEAD} text-left`}>Place</th><th className={`${HEAD} text-right`}>Estimate</th><th className={`${HEAD} text-right`}>Margin of error</th></tr>
            </thead>
            <tbody>
              {data.places.map((p) => (
                <tr key={p.geo_id} className="border-t border-[var(--border)]">
                  <td className="px-3 py-1.5"><button type="button" onClick={() => onPick(p.geo_id)} className="text-left text-[var(--link)] hover:underline cursor-pointer">{p.name}</button></td>
                  <td className="px-3 py-1.5 text-right tabular-nums">{fmtExact(p.estimate)}</td>
                  <td className="px-3 py-1.5 text-right tabular-nums" title={p.note || undefined}>{p.margin === null ? "—" : `± ${fmtExact(p.margin)}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {data && <Sources files={data.files} />}
    </div>
  );
}

export function CensusPage({ figure, geoId, onBack, navigate }: { figure: string; geoId: string | null; onBack: () => void; navigate: (path: string) => void }) {
  const open = (id: string) => navigate(`/census/${encodeURIComponent(figure)}/${encodeURIComponent(id)}`);
  const search = <PlaceSearch onPick={(place) => open(place.geo_id)} />;
  if (!geoId) return <Comparison figure={figure} onBack={onBack} onPick={open}>{search}</Comparison>;
  return (
    <History figure={figure} geoId={geoId} onBack={onBack}>
      {search}
      <button type="button" onClick={() => navigate(`/census/${encodeURIComponent(figure)}`)} className="no-print text-sm text-[var(--link)] hover:underline cursor-pointer">
        Compare this figure across places
      </button>
    </History>
  );
}
