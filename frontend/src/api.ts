import type { AuditRun, BenchmarkSummary, ClientInfo, HealthStatus, InvestigationResult, DisputeReply } from './types';

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || data.message || msg;
    } catch {
      /* ignore */
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export interface ApiKeys {
  anthropic?: string;
  olostep?: string;
}

function keyHeaders(keys?: ApiKeys): Record<string, string> {
  const h: Record<string, string> = {};
  if (keys?.anthropic?.trim()) h['X-Anthropic-Key'] = keys.anthropic.trim();
  if (keys?.olostep?.trim()) h['X-Olostep-Key'] = keys.olostep.trim();
  return h;
}

export const api = {
  health: () => jsonFetch<HealthStatus>('/v1/health'),
  clients: () => jsonFetch<{ clients: ClientInfo[] }>('/v1/clients'),
  latestRun: (clientId: string) =>
    jsonFetch<AuditRun | null>(`/v1/runs/latest?client_id=${encodeURIComponent(clientId)}`),
  benchmarks: () => jsonFetch<BenchmarkSummary>('/v1/benchmarks'),

  runDemo: (
    params: { pack: 'freight_pack' | 'supply_pack'; client_id: string; use_llm: boolean; high_value_threshold: number },
    keys?: ApiKeys,
  ) =>
    jsonFetch<AuditRun>('/v1/demo/audit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...keyHeaders(keys) },
      body: JSON.stringify(params),
    }),

  uploadAudit: (formData: FormData, keys?: ApiKeys) =>
    jsonFetch<AuditRun>('/v1/audit', {
      method: 'POST',
      headers: keyHeaders(keys),
      body: formData,
    }),

  saveDecision: (findingId: string, decision: string) =>
    jsonFetch<{ ok: boolean; finding_id: string; human_decision: string }>(
      `/v1/findings/${encodeURIComponent(findingId)}/decision`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision }),
      },
    ),

  decideRuleIR: (runId: string, ruleId: string, approvalStatus: 'APPROVED' | 'REJECTED') =>
    jsonFetch<{ ok: boolean; run: AuditRun }>(
      `/v1/runs/${encodeURIComponent(runId)}/rules/${encodeURIComponent(ruleId)}/decision`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ approval_status: approvalStatus }),
      },
    ),

  investigateFinding: (findingId: string, useLlm: boolean, keys?: ApiKeys) =>
    jsonFetch<{ ok: boolean; investigation: InvestigationResult }>(
      `/v1/findings/${encodeURIComponent(findingId)}/investigate`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...keyHeaders(keys) },
        body: JSON.stringify({ use_llm: useLlm }),
      },
    ),

  dispatchDispute: (runId: string, channel: string, webhookUrl = '') =>
    jsonFetch<{ ok: boolean; dispatch_status: string }>('/v1/disputes/dispatch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run_id: runId, channel, webhook_url: webhookUrl }),
    }),

  submitVendorReply: (runId: string, text: string, useLlm = false, keys?: ApiKeys) =>
    jsonFetch<{ ok: boolean; reply: DisputeReply & { text: string } }>('/v1/webhooks/vendor-reply', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...keyHeaders(keys) },
      body: JSON.stringify({ run_id: runId, text, use_llm: useLlm }),
    }),

  reconcileDispute: (runId: string, settlementRef: string, realizedAmount?: number) =>
    jsonFetch<{ ok: boolean; economics: AuditRun['economics']; dispute_pack: AuditRun['dispute_pack'] }>(
      '/v1/disputes/reconcile',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: runId, settlement_ref: settlementRef, realized_amount: realizedAmount ?? null }),
      },
    ),

  exportUrl: (runId: string) => `/v1/runs/${encodeURIComponent(runId)}/export.xlsx`,
};
