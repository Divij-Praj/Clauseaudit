import { Cpu, ExternalLink, KeyRound, Lock, Server, ShieldCheck } from 'lucide-react';
import type { ApiKeys } from '../api';
import type { HealthStatus } from '../types';

interface Props {
  health: HealthStatus | null;
  keys: ApiKeys;
  onKeysChange: (next: ApiKeys) => void;
}

export function SettingsView({ health, keys, onKeysChange }: Props) {
  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <h1 className="font-serif text-2xl font-normal text-slate-900">Security, Credentials & Integrations</h1>
        <p className="text-xs text-slate-600">
          Transparent system configuration, deployment auth boundaries, and optional session-only API credentials.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Session Credentials */}
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 lg:col-span-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <KeyRound className="h-4 w-4 text-slate-600" /> Session Credentials (Never Stored on Server)
            </div>
            <span className="font-mono text-[11px] text-slate-500">
              Server Keys: Claude {health?.has_anthropic ? 'SET' : 'OFF'} · Olostep {health?.has_olostep ? 'SET' : 'OFF'}
            </span>
          </div>

          <div className="space-y-3">
            <label className="block text-xs">
              <span className="font-medium text-slate-700">Deployment Bearer / X-API-Token (Optional)</span>
              <input
                type="password"
                value={keys.apiToken || ''}
                onChange={(e) => onKeysChange({ ...keys, apiToken: e.target.value })}
                placeholder="Required only when CLAUSEAUDIT_API_TOKEN is set"
                className="mt-1 w-full rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 font-mono text-xs"
              />
            </label>
            <label className="block text-xs">
              <span className="font-medium text-slate-700">
                Anthropic API Key (<code className="font-mono">{health?.model || 'claude-haiku-5-5'}</code>)
              </span>
              <input
                type="password"
                value={keys.anthropic || ''}
                onChange={(e) => onKeysChange({ ...keys, anthropic: e.target.value })}
                placeholder="sk-ant-... (optional live LLM extractor)"
                className="mt-1 w-full rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 font-mono text-xs"
              />
            </label>
            <label className="block text-xs">
              <span className="font-medium text-slate-700">Olostep API Key (Optional Live Statutory Discovery)</span>
              <input
                type="password"
                value={keys.olostep || ''}
                onChange={(e) => onKeysChange({ ...keys, olostep: e.target.value })}
                placeholder="olo_... (optional web search discovery)"
                className="mt-1 w-full rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 font-mono text-xs"
              />
            </label>
          </div>
        </div>

        {/* Security Posture & Limits */}
        <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 lg:col-span-6">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Lock className="h-4 w-4 text-slate-600" /> Active Security Boundaries
          </div>
          <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="font-medium text-slate-800">Authentication Mode</div>
              <div className="mt-0.5 font-mono text-emerald-700">
                {health?.security?.mode || 'open_local_demo'}
              </div>
              <div className="mt-1 text-[11px] text-slate-500">
                Enforced via <code className="font-mono">CLAUSEAUDIT_API_TOKEN</code> & <code className="font-mono">CLAUSEAUDIT_TENANT_TOKENS</code>.
              </div>
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="font-medium text-slate-800">Tenant Isolation & Execution</div>
              <div className="mt-0.5 font-mono text-emerald-700">Strict Client Boundary · Zero exec()</div>
              <div className="mt-1 text-[11px] text-slate-500">
                Cross-tenant run/finding access returns HTTP 403. Untrusted PDFs checked for prompt injection.
              </div>
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="font-medium text-slate-800">Upload & CSV Guardrails</div>
              <div className="mt-0.5 font-mono text-slate-800">10 MB · 50 Pages · 25k Rows</div>
              <div className="mt-1 text-[11px] text-slate-500">PDF magic header required; Excel export escapes formulas.</div>
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="font-medium text-slate-800">Webhook SSRF Policy</div>
              <div className="mt-0.5 font-mono text-slate-800">HTTPS Public Host Only</div>
              <div className="mt-1 text-[11px] text-slate-500">Blocks loopback, RFC1918 private IPs, metadata IPs, and redirects.</div>
            </div>
          </div>
        </div>
      </div>

      {/* Honest Integrations Disclosure */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Server className="h-4 w-4 text-slate-600" /> Local APIs & Integration Status
        </div>
        <div className="grid grid-cols-1 gap-3 text-xs md:grid-cols-3">
          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="flex items-center justify-between rounded border border-slate-200 bg-slate-50 p-3 hover:border-slate-400"
          >
            <div>
              <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                <Cpu className="h-3.5 w-3.5 text-emerald-700" /> FastAPI OpenAPI / Swagger
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">Live local REST & schema endpoints</div>
            </div>
            <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
          </a>

          <div className="rounded border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center gap-1.5 font-semibold text-slate-900">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-700" /> Native MCPServer (<code className="font-mono text-[11px]">mcp_server.py</code>)
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">
              Stdio local tool server; strict <code className="font-mono">ALLOWED_PACKS</code> path containment.
            </div>
          </div>

          <div className="rounded border border-slate-200 bg-slate-50 p-3">
            <div className="font-semibold text-slate-900">ERP / Tally / n8n Connectors</div>
            <div className="mt-0.5 text-[11px] text-amber-800">
              Export <code className="font-mono">.xlsx</code> & n8n JSON template provided; live bi-directional Tally/SAP sync is NOT wired yet.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
