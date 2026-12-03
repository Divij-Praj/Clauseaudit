import { Activity, BarChart3, CheckCircle2, Cpu, ExternalLink, KeyRound, Server, X } from 'lucide-react';
import type { ApiKeys } from '../api';
import type { AuditRun, BenchmarkSummary, HealthStatus } from '../types';
import { formatCount, formatINR } from '../utils/format';

interface Props {
  open: boolean;
  onClose: () => void;
  run: AuditRun | null;
  benchmarks: BenchmarkSummary | null;
  health: HealthStatus | null;
  keys: ApiKeys;
  onKeysChange: (next: ApiKeys) => void;
}

export function EngineDrawer({ open, onClose, run, benchmarks, health, keys, onKeysChange }: Props) {
  if (!open) return null;

  const heldout = benchmarks?.heldout_10_months;
  const comp = benchmarks?.architecture_comparison;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-[#14231F]/40 backdrop-blur-[2px]">
      <div className="flex h-full w-full max-w-2xl flex-col bg-[#F7F5F0] shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#E3DDD1] bg-white px-6 py-4">
          <div>
            <div className="font-mono text-[11px] uppercase tracking-wider text-[#5A6560]">
              ClauseAudit Runtime & Benchmark Proof
            </div>
            <h2 className="font-serif text-xl text-[#14231F]">
              Execution Traces, Keys & Held-Out Accuracy
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close engine drawer"
            className="rounded-lg border border-[#E3DDD1] p-1.5 text-[#5A6560] hover:bg-[#FAF8F4] hover:text-[#14231F]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          {/* BYO API Keys */}
          <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-[#14231F]">
                <KeyRound className="h-4 w-4 text-[#1F4D3F]" />
                Optional Live AI Keys (Session-Only)
              </div>
              <span className="font-mono text-[11px] text-[#5A6560]">
                Server: Claude {health?.has_anthropic ? 'ON' : 'OFF'} · Olostep {health?.has_olostep ? 'ON' : 'OFF'}
              </span>
            </div>
            <p className="mt-1 text-xs text-[#5A6560]">
              ClauseAudit compiles & audits 100% deterministically offline too. Supply keys below if you want live Claude PDF AST extraction (`{health?.model || 'claude-haiku-5-5'}`) & live Olostep statutory search per click.
            </p>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-mono text-[11px] text-[#5A6560]">Anthropic API Key</label>
                <input
                  type="password"
                  value={keys.anthropic || ''}
                  onChange={(e) => onKeysChange({ ...keys, anthropic: e.target.value })}
                  placeholder="sk-ant-..."
                  className="w-full rounded-lg border border-[#DDD6C8] bg-[#FAF8F4] px-3 py-1.5 font-mono text-xs focus:border-[#1F4D3F] focus:bg-white focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block font-mono text-[11px] text-[#5A6560]">Olostep API Key</label>
                <input
                  type="password"
                  value={keys.olostep || ''}
                  onChange={(e) => onKeysChange({ ...keys, olostep: e.target.value })}
                  placeholder="olo_..."
                  className="w-full rounded-lg border border-[#DDD6C8] bg-[#FAF8F4] px-3 py-1.5 font-mono text-xs focus:border-[#1F4D3F] focus:bg-white focus:outline-none"
                />
              </div>
            </div>
          </div>

          {/* Held-Out Benchmark Proof */}
          {heldout && (
            <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-semibold text-[#14231F]">
                  <BarChart3 className="h-4 w-4 text-[#1F4D3F]" />
                  10-Month Held-Out Evaluation ({formatCount(heldout.records)} Billing Lines)
                </div>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#EAF3EC] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#1F4D3F]">
                  <CheckCircle2 className="h-3 w-3" /> {(heldout.status_accuracy * 100).toFixed(1)}% Accuracy
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 tabular">
                <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                  <div className="text-[11px] text-[#5A6560]">Exceptions Caught</div>
                  <div className="font-mono text-sm font-semibold text-[#1F4D3F]">
                    {heldout.exceptions_caught}/{heldout.exceptions_total}
                  </div>
                </div>
                <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                  <div className="text-[11px] text-[#5A6560]">False Alarms</div>
                  <div className="font-mono text-sm font-semibold text-[#14231F]">{heldout.false_alarms}</div>
                </div>
                <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                  <div className="text-[11px] text-[#5A6560]">Rupee Recall</div>
                  <div className="font-mono text-sm font-semibold text-[#1F4D3F]">
                    {(heldout.rupee_recall * 100).toFixed(1)}% ({formatINR(heldout.caught_overcharge, true)})
                  </div>
                </div>
                <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                  <div className="text-[11px] text-[#5A6560]">Speed / 1k Lines</div>
                  <div className="font-mono text-sm font-semibold text-[#14231F]">
                    {heldout.avg_audit_ms_per_1k} ms
                  </div>
                </div>
              </div>

              {comp && (
                <div className="mt-3 rounded-lg border border-[#EAE4D8] bg-[#FAF8F4] p-3 text-xs">
                  <div className="font-semibold text-[#14231F]">
                    Why Contract-to-Code Beats Direct-LLM Context Audits
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-3">
                    <div>
                      <div className="font-mono text-[11px] font-semibold text-[#1F4D3F]">Compiled Code Engine</div>
                      <div className="mt-0.5 text-[#38453F] tabular">
                        {comp.compiled_code_engine.audit_tokens_per_1k_lines} tokens/1k rows ·{' '}
                        {comp.compiled_code_engine.audit_latency_ms_per_1k} ms · 0% arithmetic drift
                      </div>
                    </div>
                    <div>
                      <div className="font-mono text-[11px] font-semibold text-[#B4532A]">Naive LLM-Per-Row</div>
                      <div className="mt-0.5 text-[#38453F] tabular">
                        ~{formatCount(comp.naive_direct_llm_context_baseline.input_tokens_per_1k_lines)} input tokens/1k rows · O(N) cost & arithmetic drift
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Live Run Execution Traces */}
          {run && (
            <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-semibold text-[#14231F]">
                  <Activity className="h-4 w-4 text-[#1F4D3F]" />
                  SQLite Persistent Traces ({run.run_id})
                </div>
                <span className="font-mono text-[11px] text-[#5A6560]">
                  Total {run.elapsed_ms.toFixed(1)} ms · Audit {run.audit_ms.toFixed(1)} ms
                </span>
              </div>
              <div className="space-y-2">
                {run.traces.map((tr) => (
                  <div
                    key={tr.trace_id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-[#EFEBE2] bg-[#FAF8F4] px-3 py-2 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-[#14231F]">{tr.step}</span>
                        <span className="rounded bg-[#EFEBE2] px-1.5 py-0.5 font-mono text-[10px] text-[#5A6560]">
                          {tr.actor}
                        </span>
                      </div>
                      <div className="truncate font-mono text-[10px] text-[#7B8580]">
                        {JSON.stringify(tr.detail)}
                      </div>
                    </div>
                    <div className="shrink-0 text-right font-mono text-[11px] tabular text-[#1F4D3F]">
                      {tr.latency_ms.toFixed(1)} ms
                      {tr.tokens > 0 && <div className="text-[10px] text-[#5A6560]">{tr.tokens} tok</div>}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* MCP + OpenAPI + n8n Architecture Links */}
          <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
            <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-[#14231F]">
              <Server className="h-4 w-4 text-[#1F4D3F]" />
              Agentic Ecosystem & API Endpoints
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <a
                href="/docs"
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between rounded-lg border border-[#E3DDD1] bg-[#FAF8F4] px-3 py-2 text-xs font-medium text-[#14231F] hover:border-[#1F4D3F]"
              >
                <span className="flex items-center gap-2">
                  <Cpu className="h-3.5 w-3.5 text-[#1F4D3F]" /> OpenAPI / Swagger Docs
                </span>
                <ExternalLink className="h-3.5 w-3.5 text-[#5A6560]" />
              </a>
              <div className="rounded-lg border border-[#E3DDD1] bg-[#FAF8F4] px-3 py-2 text-xs">
                <div className="font-medium text-[#14231F]">Native MCPServer (4 tools)</div>
                <div className="font-mono text-[10px] text-[#5A6560]">
                  audit_contract_pack · approve_dispute_line · classify_vendor_dispute_reply · lookup_gst_or_pincode_rule
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
