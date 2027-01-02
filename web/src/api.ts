export interface WarehouseStats {
  counts: {
    people_count?: number;
    federal_members_count?: number;
    organizations_count?: number;
    bills_count?: number;
    member_votes_estimate?: number;
    campaign_finance_rows?: number;
    campaign_finance_total_receipts?: number;
    pac_transfer_rows?: number;
    nonprofit_organizations_count?: number;
    lobbying_filings_count?: number;
    federal_awards_count?: number;
    bill_clauses_estimate?: number;
  };
  generated_at: string;
  coverage_notes: string[];
}

export interface SearchResponse {
  query: string;
  type: string;
  people: Array<{
    person_id: string;
    full_name: string;
    primary_namespace: string;
    primary_external_id: string;
    career_recorded_votes?: number | null;
    career_bills_sponsored?: number | null;
    fec_total_receipts?: number | null;
    fec_cycles_reported?: number | null;
    state_jurisdiction?: string | null;
    state_recorded_votes?: number | null;
    reliability_tier: string;
  }>;
  organizations: Array<{
    organization_id: string;
    organization_name: string;
    organization_type: string;
    primary_namespace: string;
    primary_external_id: string;
    reliability_tier: string;
  }>;
  bills: Array<{
    bill_id: string;
    jurisdiction: string;
    legislative_session: string;
    bill_type: string;
    bill_number: string;
    title: string | null;
    introduced_date: string | null;
    latest_action_date: string | null;
    latest_action: string | null;
    canonical_url?: string | null;
    reliability_tier: string;
  }>;
  clauses: Array<{
    chunk_id: string;
    congress: number | null;
    bill_type: string | null;
    bill_number: string | null;
    version_code: string | null;
    section_number: string | null;
    heading: string | null;
    excerpt: string;
    canonical_url?: string | null;
    reliability_tier: string;
  }>;
  known_gaps: string[];
  total_results: number;
}

export interface BriefResponse {
  configured: boolean;
  model?: string | null;
  markdown?: string | null;
  sources: string[];
  message?: string;
  setup_hint?: string;
}

export interface TimelineStep {
  occurred_on: string | null;
  occurred_at: string | null;
  kind: string;
  chamber: string | null;
  description: string | null;
  action_code: string | null;
  roll_call_id: string | null;
  result: string | null;
  yea_total: number | null;
  nay_total: number | null;
  amendment_type: string | null;
  amendment_number: string | null;
  url: string | null;
  source_table: string;
}

export interface BillTimelineSteps {
  bill_id: string;
  steps: TimelineStep[];
  more: boolean;
  notes: string[];
}

export interface CardMeasure {
  measure: string;
  label: string;
  unit: "share" | "count" | "scale";
  numerator: number | null;
  denominator: number | null;
  value: number | null;
  peer_median: number | null;
  peer_members: number | null;
  comparison: string;
  why_not_compared: string | null;
  fec_candidate_id: string | null;
  election_cycle: number | null;
  reliability_tier: string;
}

export interface AmendmentWords {
  status: "held" | "not_found" | "not_loaded";
  versions: Array<{ entry: number; page_key: string; words: string | null; characters: number | null; url: string | null; notes: string[] }>;
}

export interface LawEffects {
  law_number: string;
  sections: Array<{ usc_identifier: string; usc_title: string | null; usc_section: string | null; heading: string | null; role: string; statute_page: string | null }>;
  regulations: Array<{ cfr_title: number; cfr_part: string; first_edition: number; last_edition: number; heading: string | null }>;
  regulations_by_section: Array<{ cfr_title: number; cfr_part: string; first_edition: number; last_edition: number; heading: string | null; sections: string[] }>;
  rules: Array<{ publication_date: string; document_number: string; document_type: string; parts: string[]; title: string | null; html_url: string | null }>;
  rule_totals: { documents: number; final_rules: number };
  notes: string[];
}

export interface CardSeat {
  congress: number;
  chamber: string;
  party: string;
  state: string;
  notes: string[];
  measures: CardMeasure[];
}

export interface SeriesInfo {
  id: string;
  title: string;
  detail: string | null;
  unit: string | null;
  frequency: string;
  first_period: string | null;
  last_period: string | null;
  publisher: string;
}

export interface SourceFile {
  remote_url: string;
  checksum_sha256: string | null;
  downloaded_at: string | null;
}

export interface SeriesValues {
  series: SeriesInfo;
  values: Array<{ period: string; amount: number | null; status: string | null }>;
  more: boolean;
  files: SourceFile[];
}

export interface CensusFigure {
  id: string;
  label: string;
  table: string;
  universe: string | null;
}

export interface CensusFigureFound extends CensusFigure {
  lines_in_table: number;
  releases: { five_year: number[]; one_year: number[] };
}

export interface CensusPlace {
  geo_id: string;
  name: string | null;
  kind: string;
}

export interface CensusReading {
  estimate: number | null;
  margin: number | null;
  note: string | null;
}

export type CensusYear = CensusReading & { year: number; other_label: string | null };

export interface CensusHistory {
  figure: CensusFigure;
  place: { geo_id: string; name: string | null };
  note: string | null;
  five_year: CensusYear[];
  one_year: CensusYear[];
  files: SourceFile[];
}

export interface CensusComparison {
  figure: CensusFigure;
  year: number;
  years_covered: number;
  kind: string;
  places: Array<CensusReading & { geo_id: string; name: string | null }>;
  places_with_a_figure: number;
  places_without_a_figure: number;
  more: boolean;
  files: SourceFile[];
}

export interface PublishedDataset {
  catalog: string;
  record_key: string;
  title: string;
  publisher: string | null;
  modified: string | null;
  years: string | null;
  page_url: string | null;
  file_urls: string[] | null;
  formats: string[] | null;
  join_keys: string[] | null;
}

export interface DatasetsFound {
  query: string;
  /** null: this installation has no list of our own datasets. */
  held: { id: string; title: string; state: string; state_means: string; tables: string[] }[] | null;
  listed: number;
  found: number;
  datasets: PublishedDataset[];
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

function encodePathId(id: string): string {
  return id.split("/").map(encodeURIComponent).join("/");
}

export interface LoadingProgress {
  running: Array<{ dataset_id: string; title: string; started_at: string; long: boolean }>;
  recent: Array<{ line: string; finished_at: string; seconds: number; exit_code: number; error: string | null }>;
  parts: Array<{ dataset_id: string; title: string; unit: string; held: number; published: number }>;
  parts_unread: string[];
  sources: Array<{
    dataset_id: string;
    title: string;
    loaded_at: string | null;
    passed: number;
    checks: number;
    checked_at: string | null;
    state: "problems" | "could_not_run" | "failed" | "unchecked" | "changed" | "passed";
    failing: Array<{ check_id: string; title: string; status: string; problem_count: number; problems: string[]; checked_at: string }>;
  }>;
}

export const apiClient = {
  getProgress: () => fetchJson<LoadingProgress>("/api/progress"),
  getStats: () => fetchJson<WarehouseStats>("/api/stats"),
  search: (q: string, type = "all", limit = 25) =>
    fetchJson<SearchResponse>(
      `/api/search?q=${encodeURIComponent(q)}&type=${encodeURIComponent(type)}&limit=${limit}`
    ),
  getPerson: (ns: string, id: string) =>
    fetchJson<any>(`/api/person/${encodeURIComponent(ns)}/${encodePathId(id)}`),
  getPersonIndividualDonors: (ns: string, id: string, limit = 25) =>
    fetchJson<any>(
      `/api/person/${encodeURIComponent(ns)}/${encodePathId(id)}/individual-donors?limit=${limit}`
    ),
  getOrganization: (ns: string, id: string) =>
    fetchJson<any>(`/api/organization/${encodeURIComponent(ns)}/${encodePathId(id)}`),
  getBill: (congress: string | number, billType: string, billNumber: string) =>
    fetchJson<any>(
      `/api/bills/${encodeURIComponent(String(congress))}/${encodeURIComponent(billType)}/${encodeURIComponent(billNumber)}`
    ),
  getStateBill: (jurisdiction: string, session: string, billType: string, billNumber: string) =>
    fetchJson<any>(
      `/api/state-bills/${encodeURIComponent(jurisdiction)}/${encodeURIComponent(session)}/${encodeURIComponent(billType)}/${encodeURIComponent(billNumber)}`
    ),
  getAmendmentWords: (congress: string, number: string) =>
    fetchJson<AmendmentWords>(`/api/senate-amendment/${encodeURIComponent(congress)}/${encodeURIComponent(number)}/words`),
  getLawEffects: (law: string) => fetchJson<LawEffects>(`/api/law/${encodeURIComponent(law)}`),
  getBillTimeline: (billId: string) => fetchJson<BillTimelineSteps>(`/api/bill-timeline/${encodeURIComponent(billId)}`),
  getReportCard: (bioguide: string) =>
    fetchJson<{ bioguide: string; full_name: string | null; seats: CardSeat[] }>(`/api/report-card/${encodeURIComponent(bioguide)}`),
  findSeries: (q: string, limit = 25) =>
    fetchJson<{ query: string; series: SeriesInfo[] }>(`/api/series/search?q=${encodeURIComponent(q)}&limit=${limit}`),
  findDatasets: (q: string, limit = 50) => fetchJson<DatasetsFound>(`/api/datasets/search?q=${encodeURIComponent(q)}&limit=${limit}`),
  getSeries: (id: string) => fetchJson<SeriesValues>(`/api/series/${encodeURIComponent(id)}?limit=100000`),
  findCensusFigures: (q: string, limit = 25) =>
    fetchJson<{ query: string; figures: CensusFigureFound[]; more: boolean }>(
      `/api/census/figures?q=${encodeURIComponent(q)}&limit=${limit}`
    ),
  findCensusPlaces: (q: string, limit = 12) =>
    fetchJson<{ places: CensusPlace[]; more: boolean }>(`/api/census/places?q=${encodeURIComponent(q)}&limit=${limit}`),
  getCensusHistory: (figure: string, geoId: string) =>
    fetchJson<CensusHistory>(`/api/census/${encodeURIComponent(figure)}/place/${encodeURIComponent(geoId)}`),
  compareCensusPlaces: (figure: string, level: string, window: number, lowestFirst: boolean, limit = 100) =>
    fetchJson<CensusComparison>(
      `/api/census/${encodeURIComponent(figure)}/level/${encodeURIComponent(level)}?window=${window}&lowest_first=${lowestFirst}&limit=${limit}`
    ),
  browseDatasets: (params: {
    q?: string;
    kind?: string;
    status?: string;
    catalog?: string;
    join_key?: string;
    limit?: number;
    offset?: number;
  }) => {
    const sp = new URLSearchParams();
    if (params.q) sp.set("q", params.q);
    if (params.kind) sp.set("kind", params.kind);
    if (params.status) sp.set("status", params.status);
    if (params.catalog) sp.set("catalog", params.catalog);
    if (params.join_key) sp.set("join_key", params.join_key);
    if (params.limit) sp.set("limit", String(params.limit));
    if (params.offset) sp.set("offset", String(params.offset));
    return fetchJson<DatasetBrowseResponse>(`/api/datasets/browse?${sp.toString()}`);
  },
  getDatasetDetail: (kind: string, id: string) =>
    fetchJson<DatasetDetail>(`/api/datasets/detail/${encodeURIComponent(kind)}/${encodeURIComponent(id)}`),
  previewTable: (schema: string, table: string, limit = 25) =>
    fetchJson<TablePreview>(
      `/api/datasets/preview/${encodeURIComponent(schema)}/${encodeURIComponent(table)}?limit=${limit}`
    ),
  tokenizeLegalText: (text: string, congress?: number) =>
    fetchJson<{ congress: number | null; tokens: LegalToken[] }>("/api/reader/tokenize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, congress: congress ?? null }),
    }),
  getOpsOverview: (limit = 40, errorsOnly = false) =>
    fetchJson<OpsOverview>(`/api/ops/overview?limit=${limit}&errors_only=${errorsOnly}`),
  getCommandSpans: (commandId: string) =>
    fetchJson<OpsCommandSpans>(`/api/ops/commands/${encodeURIComponent(commandId)}/spans`),
  generateBrief: (payload: Record<string, unknown>) =>
    fetchJson<BriefResponse>("/api/brief", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};

export interface DatasetCard {
  uid: string;
  kind: string;
  id: string;
  title: string;
  summary: string;
  status: string;
  status_label: string;
  source_group: string;
  publisher: string;
  modified: string;
  years: string;
  formats: string[];
  join_keys: string[];
  tables: string[];
  field_count: number;
  has_preview: boolean;
  url: string | null;
}

export interface DatasetBrowseResponse {
  query: string;
  total: number;
  limit: number;
  offset: number;
  items: DatasetCard[];
  facets: {
    kinds: Record<string, number>;
    statuses: Record<string, number>;
    catalogs: Record<string, number>;
    join_keys: Record<string, number>;
  };
  warnings: string[];
}

export interface DatasetDetail extends DatasetCard {
  licence: string;
  access: string;
  keywords?: string;
  previewable_tables: string[];
  fields: Array<{ name: string; status: string; tables: string[] }>;
  guides: Array<{ path: string; title: string }>;
  load_state: {
    loaded_at: string | null;
    last_status: string | null;
    run_count: number;
    checks: Array<{ check_id: string; status: string; problem_count: number; checked_at: string | null }>;
  } | null;
  file_urls: string[];
  raw_metadata: Record<string, unknown> | null;
}

export interface TablePreview {
  schema: string;
  table: string;
  row_estimate: number | null;
  limit: number;
  columns: Array<{ name: string; type: string }>;
  rows: Array<Array<unknown>>;
}

export interface LegalToken {
  kind: string;
  text: string;
  start?: number;
  end?: number;
  canonical_key?: string;
  label?: string;
  tooltip?: string;
  href?: string | null;
  external_url?: string | null;
}

export interface OpsCommandRun {
  command_id: string;
  command: string;
  argv: string[];
  started_at: string;
  finished_at: string;
  seconds: number;
  exit_code: number;
  error: string | null;
}

export interface OpsSpan {
  span_id: number;
  command_id?: string;
  seq?: number;
  parent_seq?: number | null;
  kind: string;
  name: string;
  started_at: string;
  seconds: number;
  status: string;
  fields?: Record<string, unknown>;
}

export interface OpsOverview {
  summary: {
    commands_7d: number;
    failed_commands_7d: number;
    error_spans_7d: number;
    failing_checks: number;
  };
  commands: OpsCommandRun[];
  slow_spans: OpsSpan[];
  failing_checks: Array<{ check_id: string; dataset_id: string; status: string; problem_count: number; checked_at: string }>;
  warnings: string[];
}

export interface OpsCommandSpans {
  command: OpsCommandRun;
  spans: OpsSpan[];
}

export function fmtUsd(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${sign}$${(abs / 1e3).toFixed(1)}K`;
  return `${sign}$${abs.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
}

export function fmtNum(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return Math.round(value).toLocaleString();
}

export function fmtDate(value: string | null | undefined): string {
  if (!value) return "—";
  return value.slice(0, 10);
}

/** The words of a published HTML passage, one paragraph per line. Nothing in it is run or loaded. */
export function plainText(html: string): string {
  const lines = html.replace(/<\/(p|li|h\d)>|<br\s*\/?>/gi, "$&\n");
  const words = new DOMParser().parseFromString(lines, "text/html").body.textContent ?? "";
  return words.replace(/[ \t]*\n\s*/g, "\n").trim();
}

/** A figure as published, without rounding away its decimals. */
export function fmtExact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString(undefined, { maximumFractionDigits: 6 });
}

/** Save rows as a CSV file, made in the browser. */
export function saveCsv(name: string, rows: Array<Record<string, unknown>>): void {
  if (!rows.length) return;
  const cell = (value: unknown) => {
    const raw = value === null || value === undefined ? "" : String(value);
    // A spreadsheet would run a published name such as "=..." as a formula; a leading quote keeps it text. Numbers stay as they are.
    const text = typeof value === "string" && /^\s*[=+\-@]|^[\t\r\n]/.test(raw) && !/^-?\d+(\.\d+)?$/.test(raw) ? `'${raw}` : raw;
    return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const columns = Object.keys(rows[0]);
  const text = [columns.join(","), ...rows.map((row) => columns.map((c) => cell(row[c])).join(","))].join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text + "\n"], { type: "text/csv" }));
  link.download = `${name.replace(/[^\w.-]+/g, "_")}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}
