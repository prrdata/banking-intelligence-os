export interface HealthResponse {
  status: string;
  bank_name: string;
  currency: string;
  llm_mode: string;
  pii_masking_enabled: boolean;
  audit_logging_enabled: boolean;
}

export interface Citation {
  chunk_id: string;
  doc_id: string;
  title: string;
  category: string;
  effective_date: string;
  section: string;
  citation_tag: string;
  rrf_score: number;
  bm25_score: number;
  semantic_score: number;
  content: string;
}

export interface CopilotHighlight {
  label: string;
  value: string;
  tone?: 'navy' | 'teal' | 'amber' | 'danger';
}

export interface CopilotTable {
  title: string;
  columns: string[];
  rows: string[][];
}

export interface CopilotResponse {
  copilot: string;
  answer: string;
  highlights?: CopilotHighlight[];
  tables?: CopilotTable[];
  tools_called: string[];
  citations: Citation[];
  llm_mode: string;
  latency_ms: number;
}

const API_BASE = '/api';

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, init);
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`API ${res.status}: ${errText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => fetchJson<HealthResponse>('/health'),
  rms: () => fetchJson<any[]>('/rms'),
  executiveOverview: () => fetchJson<any>('/executive/overview'),
  rmWorkbench: (rmId: string) => fetchJson<any>(`/rm/${encodeURIComponent(rmId)}/workbench`),
  customer360: (cifId: string, role: string, rmId?: string) =>
    fetchJson<any>(`/customers/${encodeURIComponent(cifId)}`, {
      headers: {
        'X-User-Role': role,
        ...(rmId ? { 'X-RM-ID': rmId } : {}),
      },
    }),
  knowledgeDocuments: () => fetchJson<any[]>('/knowledge/documents'),
  knowledgeSearch: (query: string, category?: string) =>
    fetchJson<any>('/knowledge/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, top_k: 4, category: category || null }),
    }),
  rmCopilot: (rm_id: string, prompt: string) =>
    fetchJson<CopilotResponse>('/copilot/rm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ rm_id, prompt }),
    }),
  executiveCopilot: (prompt: string) =>
    fetchJson<CopilotResponse>('/copilot/executive', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt, actor_id: 'EXEC_CEO_DEMO' }),
    }),
  auditLogs: () => fetchJson<any[]>('/governance/audit-logs?limit=30'),
};

export function fmtAed(val: number | null | undefined, compact = false): string {
  if (val == null || Number.isNaN(val)) return 'AED 0';
  if (compact) {
    const abs = Math.abs(val);
    const sign = val < 0 ? '-' : '';
    if (abs >= 1e9) return `${sign}AED ${(abs / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${sign}AED ${(abs / 1e6).toFixed(2)}M`;
    if (abs >= 1e3) return `${sign}AED ${(abs / 1e3).toFixed(0)}K`;
  }
  return `AED ${Math.round(val).toLocaleString('en-US')}`;
}
