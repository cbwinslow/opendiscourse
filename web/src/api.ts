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

export const apiClient = {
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
  generateBrief: (payload: Record<string, unknown>) =>
    fetchJson<BriefResponse>("/api/brief", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};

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
