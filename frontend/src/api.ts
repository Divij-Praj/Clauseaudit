import type {
  AuditRun,
  BenchmarkSummary,
  ClientInfo,
  HealthStatus,
  InvestigationResult,
  DisputeReply,
  RunSummaryItem,
} from './types';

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
  apiToken?: string;
}

function keyHeaders(keys?: ApiKeys, clientId?: string): Record<string, string> {
  const h: Record<string, string> = {};
  if (keys?.anthropic?.trim()) h['X-Anthropic-Key'] = keys.anthropic.trim();
  if (keys?.olostep?.trim()) h['X-Olostep-Key'] = keys.olostep.trim();
  if (keys?.apiToken?.trim()) h['X-API-Token'] = keys.apiToken.trim();
  if (clientId) h['X-Client-Id'] = clientId;
  return h;
}

export const api = {
  health: () => jsonFetch<HealthStatus>('/v1/health'),
  clients: (keys?: ApiKeys) =>
    jsonFetch<{ clients: ClientInfo[] }>('/v1/clients', { headers: keyHeaders(keys) }),
  listRuns: (clientId: string, includeDemo = true, keys?: ApiKeys) =>
    jsonFetch<{ runs: RunSummaryItem[] }>(
      `/v1/runs?client_id=${encodeURIComponent(clientId)}&include_demo=${includeDemo}`,
      { headers: keyHeaders(keys, clientId) },
    ),
  latestRun: (clientId: string, mode?: 'demo' | 'live', keys?: ApiKeys) =>
    jsonFetch<AuditRun | null>(
      `/v1/runs/latest?client_id=${encodeURIComponent(clientId)}${mode ? `&mode=${mode}` : ''}`,
      { headers: keyHeaders(keys, clientId) },
    ),
  loadRun: (runId: string, clientId?: string, keys?: ApiKeys) =>
    jsonFetch<AuditRun>(`/v1/runs/${encodeURIComponent(runId)}`, { headers: keyHeaders(keys, clientId) }),
  benchmarks: () => jsonFetch<BenchmarkSummary>('/v1/benchmarks'),

  runDemo: (
    params: { pack: 'freight_pack' | 'supply_pack'; client_id: string; use_llm: boolean; high_value_threshold: number },
    keys?: ApiKeys,
  ) =>
    jsonFetch<AuditRun>('/v1/demo/audit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...keyHeaders(keys, params.client_id) },
      body: JSON.stringify(params),
    }),

  resetDemo: (clientId?: string, keys?: ApiKeys) =>
    jsonFetch<{ ok: boolean; deleted_demo_runs: number }>('/v1/demo/reset', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...keyHeaders(keys, clientId) },
      body: JSON.stringify({ client_id: clientId ?? null }),
    }),

  uploadAudit: (formData: FormData, clientId: string, keys?: ApiKeys) =>
    jsonFetch<AuditRun>('/v1/audit', {
      method: 'POST',
      headers: keyHeaders(keys, clientId),
      body: formData,
    }),

  saveDecision: (findingId: string, decision: string, clientId: string, keys?: ApiKeys) =>
    jsonFetch<{ ok: boolean; finding_id: string; human_decision: string }>(
      `/v1/findings/${encodeURIComponent(findingId)}/decision`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...keyHeaders(keys, clientId) },
        body: JSON.stringify({ decision }),
      },
    ),

  decideRuleIR: (runId: string, ruleId: string, approvalStatus: 'APPROVED' | 'REJECTED', clientId: string, keys?: ApiKeys) =>
    jsonFetch<{ ok: boolean; run: AuditRun }>(
      `/v1/runs/${encodeURIComponent(runId)}/rules/${encodeURIComponent(ruleId)}/decision`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...keyHeaders(keys, clientId) },
        body: JSON.stringify({ approval_status: approvalStatus }),
      },
    ),

  investigateFinding: (findingId: string, useLlm: boolean, clientId: string, keys?: ApiKeys) =>
    jsonFetch<{ ok: boolean; investigation: InvestigationResult }>(
      `/v1/findings/${encodeURIComponent(findingId)}/investigate`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...keyHeaders(keys, clientId) },
        body: JSON.stringify({ use_llm: useLlm }),
      },
    ),

  dispatchDispute: (runId: string, channel: string, webhookUrl = '', clientId?: string, keys?: ApiKeys) =>
    jsonFetch<{ ok: boolean; dispatch_status: string }>('/v1/disputes/dispatch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...keyHeaders(keys, clientId) },
      body: JSON.stringify({ run_id: runId, channel, webhook_url: webhookUrl }),
    }),

  submitVendorReply: (runId: string, text: string, useLlm = false, clientId?: string, keys?: ApiKeys) =>
    jsonFetch<{ ok: boolean; reply: DisputeReply & { text: string }; economics: AuditRun['economics'] }>(
      '/v1/webhooks/vendor-reply',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...keyHeaders(keys, clientId) },
        body: JSON.stringify({ run_id: runId, text, use_llm: useLlm }),
      },
    ),

  recordRecoveryEvent: (
    params: {
      run_id: string;
      event_type: string;
      amount: number;
      reference_no: string;
      note?: string;
      idempotency_key?: string;
    },
    clientId?: string,
    keys?: ApiKeys,
  ) =>
    jsonFetch<{ ok: boolean; idempotent_hit: boolean; economics: AuditRun['economics']; dispute_pack: AuditRun['dispute_pack'] }>(
      '/v1/disputes/events',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...keyHeaders(keys, clientId) },
        body: JSON.stringify(params),
      },
    ),

  exportUrl: (runId: string) => `/v1/runs/${encodeURIComponent(runId)}/export.xlsx`,
};
