import { useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Code2,
  Copy,
  FileText,
  Lock,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import type { AuditRun } from '../types';
import { formatCount, formatINR } from '../utils/format';

interface Props {
  run: AuditRun;
  onRuleDecision?: (ruleId: string, status: 'APPROVED' | 'REJECTED') => Promise<void>;
}

export function CompilerView({ run, onRuleDecision }: Props) {
  const { contract, verification, audit_ms, cache_hit_contract, counts } = run;
  const [copied, setCopied] = useState(false);
  const [busyRule, setBusyRule] = useState<string | null>(null);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(contract.compiled_code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* ignore */
    }
  };

  const handleRuleDecision = async (ruleId: string, status: 'APPROVED' | 'REJECTED') => {
    if (!onRuleDecision) return;
    setBusyRule(ruleId);
    try {
      await onRuleDecision(ruleId, status);
    } finally {
      setBusyRule(null);
    }
  };

  const ruleIR = contract.rule_ir ?? [];
  const pendingCount = ruleIR.filter((r) => r.approval_status === 'PENDING_APPROVAL').length;

  return (
    <div className="space-y-6">
      {/* Verification & Compiler Banner */}
      <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-medium uppercase tracking-wider text-[#5A6560]">
              <span>Inspectable Rule IR & Zero-Exec DSL</span>
              <span>•</span>
              <span className="font-mono text-[#14231F]">{contract.contract_id}</span>
              <span>•</span>
              <span className="inline-flex items-center gap-1 rounded-full bg-[#E9EFEA] px-2 py-0.5 text-[11px] font-medium text-[#1F4D3F]">
                <Sparkles className="h-3 w-3" />
                {contract.compiler_method}
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-[#EFEBE2] px-2 py-0.5 font-mono text-[11px] text-[#14231F]">
                <Lock className="h-3 w-3" /> {contract.ast_version || '2.0-ir-whitelisted'}
              </span>
              {cache_hit_contract && (
                <span className="rounded-full bg-[#EFEBE2] px-2 py-0.5 text-[11px] text-[#5A6560]">
                  SHA-256 Cache Hit
                </span>
              )}
            </div>
            <h2 className="mt-1.5 font-serif text-2xl font-normal text-[#14231F]">
              {contract.contract_title}
            </h2>
            <p className="mt-0.5 text-sm text-[#5A6560]">
              Vendor: <span className="font-medium text-[#14231F]">{contract.vendor_name}</span>{' '}
              <span className="font-mono text-xs text-[#5A6560]">GSTIN {contract.vendor_gstin}</span>{' '}
              · <span className="font-mono text-xs">{contract.service_category || 'GTA_ROAD_FREIGHT'}</span>
            </p>
          </div>

          <div
            className={`flex items-center gap-3 rounded-lg border px-4 py-3 ${
              verification.all_passed
                ? 'border-[#C6DACB] bg-[#F1F6F2] text-[#1F4D3F]'
                : 'border-[#E6C5B8] bg-[#FDF4F0] text-[#B4532A]'
            }`}
          >
            {verification.all_passed ? (
              <ShieldCheck className="h-5 w-5 shrink-0" />
            ) : (
              <AlertTriangle className="h-5 w-5 shrink-0" />
            )}
            <div>
              <div className="text-sm font-semibold tabular">
                {verification.passed}/{verification.total} Invariants & Statutory Checks Passed
              </div>
              <div className="text-xs opacity-85">
                {pendingCount > 0
                  ? `${pendingCount} ambiguous rule(s) paused pending approval`
                  : `Audited ${formatCount(counts.total_lines)} lines via IR in ${audit_ms.toFixed(1)} ms`}
              </div>
            </div>
          </div>
        </div>

        {/* Invariant Pills Grid */}
        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {verification.checks.map((chk) => (
            <div
              key={chk.name}
              className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs ${
                chk.passed
                  ? 'border-[#DCE8DF] bg-[#F7FAF8] text-[#14231F]'
                  : 'border-[#E8C5B8] bg-[#FDF4F0] text-[#B4532A]'
              }`}
            >
              <CheckCircle2
                className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${chk.passed ? 'text-[#1F4D3F]' : 'text-[#B4532A]'}`}
              />
              <div className="min-w-0">
                <div className="font-medium">{chk.name}</div>
                <div className="line-clamp-2 text-[11px] text-[#5A6560]" title={chk.detail}>
                  {chk.detail}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Inspectable Rule IR Matrix (With Confidence, Dates & Ambiguity Approval Gate) */}
      {ruleIR.length > 0 && (
        <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#14231F]">
                Inspectable Intermediate Representation (Rule IR) & Approval Gate
              </h3>
              <p className="text-xs text-[#5A6560]">
                Ambiguous clauses pause in <code className="font-mono">PENDING_APPROVAL</code> and yield{' '}
                <code className="font-mono">UNABLE_TO_ESTABLISH</code> instead of false vendor claims.
              </p>
            </div>
            <span className="rounded-full bg-[#EFEBE2] px-2.5 py-0.5 font-mono text-xs text-[#14231F]">
              {ruleIR.length} compiled rules
            </span>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
            {ruleIR.map((ir) => {
              const isPending = ir.approval_status === 'PENDING_APPROVAL';
              return (
                <div
                  key={ir.rule_id}
                  className={`flex flex-col justify-between rounded-lg border p-3.5 text-xs ${
                    isPending
                      ? 'border-[#E6C5B8] bg-[#FDF4F0]'
                      : 'border-[#EAE4D8] bg-[#FAF8F4]'
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="rounded bg-[#14231F] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white">
                        {ir.rule_id}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                          isPending
                            ? 'bg-[#B4532A] text-white'
                            : ir.approval_status === 'REJECTED'
                            ? 'bg-[#5A6560] text-white'
                            : 'bg-[#EAF3EC] text-[#1F4D3F]'
                        }`}
                      >
                        {ir.approval_status} · {(ir.confidence * 100).toFixed(0)}%
                      </span>
                    </div>
                    <div className="mt-2 font-semibold text-[#14231F]">{ir.title}</div>
                    <div className="mt-0.5 font-mono text-[10px] text-[#5A6560]">
                      {ir.clause_id} (p.{ir.page}) · {ir.effective_from} → {ir.effective_to}
                    </div>
                    {ir.ambiguity_reason && (
                      <div className="mt-2 rounded bg-white/80 p-2 text-[11px] text-[#B4532A]">
                        {ir.ambiguity_reason}
                      </div>
                    )}
                    <pre className="mt-2 max-h-24 overflow-auto rounded bg-white p-2 font-mono text-[10px] text-[#38453F]">
                      {JSON.stringify(ir.normalized_spec, null, 1)}
                    </pre>
                  </div>

                  {isPending && onRuleDecision && (
                    <div className="mt-3 flex gap-2 border-t border-[#E8D0C6] pt-2.5">
                      <button
                        type="button"
                        disabled={busyRule === ir.rule_id}
                        onClick={() => handleRuleDecision(ir.rule_id, 'APPROVED')}
                        className="flex-1 rounded bg-[#1F4D3F] py-1.5 text-[11px] font-semibold text-white hover:bg-[#16382D] disabled:opacity-50"
                      >
                        Approve & Re-Audit
                      </button>
                      <button
                        type="button"
                        disabled={busyRule === ir.rule_id}
                        onClick={() => handleRuleDecision(ir.rule_id, 'REJECTED')}
                        className="rounded border border-[#B4532A] px-2.5 py-1.5 text-[11px] font-medium text-[#B4532A] hover:bg-white disabled:opacity-50"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Split Screen: Source PDF Clauses vs Auditable Zero-Exec Spec */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Contract Clauses + Rate Matrix */}
        <div className="space-y-4 lg:col-span-6">
          <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-[#1F4D3F]" />
                <h3 className="text-sm font-semibold text-[#14231F]">
                  Extracted Legal Clauses (Source PDF)
                </h3>
              </div>
              <span className="rounded-full bg-[#EFEBE2] px-2.5 py-0.5 font-mono text-xs text-[#5A6560]">
                {contract.clauses.length} clauses
              </span>
            </div>

            <div className="space-y-3">
              {contract.clauses.map((cl) => (
                <div
                  key={`${cl.clause_id}-${cl.rule_type}`}
                  className="rounded-lg border border-[#EAE4D8] bg-[#FAF8F4] p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-[#14231F] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[#F7F5F0]">
                        {cl.clause_id}
                      </span>
                      <span className="text-xs font-semibold text-[#14231F]">{cl.title}</span>
                    </div>
                    <div className="flex items-center gap-1.5 text-[11px] text-[#5A6560]">
                      <span className="rounded border border-[#E3DDD1] bg-white px-1.5 py-0.5 font-mono">
                        p. {cl.page}
                      </span>
                      <span className="rounded bg-[#EFEBE2] px-1.5 py-0.5 font-mono">{cl.rule_type}</span>
                    </div>
                  </div>
                  <blockquote className="mt-2 border-l-2 border-[#1F4D3F] pl-3 text-xs italic leading-relaxed text-[#38453F]">
                    "{cl.quote}"
                  </blockquote>
                </div>
              ))}
            </div>
          </div>

          {/* Parsed Commercial Schedule Card */}
          <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
            <h3 className="mb-3 text-sm font-semibold text-[#14231F]">
              Normalized Commercial Terms Schedule
            </h3>
            {contract.contract_type === 'freight_3pl' ? (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Volumetric Divisor</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      L×B×H / {contract.volumetric_divisor}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Fuel Surcharge Cap</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {contract.fuel_cap_pct}% max
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">RTO Policy</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {contract.rto_pct_of_forward}% of Forward
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">ODA Fee Cap</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {formatINR(contract.oda_fee)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">GST Slab (SAC)</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {contract.gst_rate_pct}% ({contract.sac_hsn_code})
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Metro ODA Exempt</div>
                    <div className="truncate font-mono text-xs font-semibold" title={contract.oda_excluded_metro_prefixes.join(', ')}>
                      {contract.oda_excluded_metro_prefixes.join(', ')}
                    </div>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E3DDD1] text-[#5A6560]">
                        <th className="py-1.5 font-medium">Zone</th>
                        <th className="py-1.5 font-medium">Base (0.5 kg)</th>
                        <th className="py-1.5 font-medium">Addl / 0.5 kg</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F0ECE3] font-mono tabular">
                      {Object.entries(contract.zone_rates).map(([z, r]) => (
                        <tr key={z}>
                          <td className="py-1.5 font-semibold text-[#14231F]">{z}</td>
                          <td className="py-1.5">{formatINR(r.base)}</td>
                          <td className="py-1.5">{formatINR(r.addl)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Free Goods Scheme</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      Buy {contract.scheme_buy_qty} Get {contract.scheme_free_qty}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Freight Free Above</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {formatINR(contract.freight_free_above)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Volume Tiers</div>
                    <div className="font-mono text-xs font-semibold tabular">
                      {contract.volume_rebates.map((t) => `${t.discount_pct}% ≥ ${t.min_qty}`).join(' · ')}
                    </div>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E3DDD1] text-[#5A6560]">
                        <th className="py-1.5 font-medium">SKU</th>
                        <th className="py-1.5 font-medium">Material</th>
                        <th className="py-1.5 font-medium">Contract Rate</th>
                        <th className="py-1.5 font-medium">HSN / GST</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F0ECE3] tabular">
                      {Object.entries(contract.sku_rates).map(([sku, info]) => (
                        <tr key={sku}>
                          <td className="py-1.5 font-mono font-semibold">{sku}</td>
                          <td className="py-1.5 text-[#38453F]">{info.name}</td>
                          <td className="py-1.5 font-mono">{formatINR(info.unit_rate)}</td>
                          <td className="py-1.5 font-mono text-[#5A6560]">
                            {info.hsn} ({info.gst_pct}%)
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right: Read-Only Auditable Python Spec */}
        <div className="lg:col-span-6">
          <div className="flex h-full flex-col overflow-hidden rounded-xl border border-[#243832] bg-[#14231F] text-[#F7F5F0] shadow-xs">
            <div className="flex items-center justify-between border-b border-[#253B34] px-4 py-3">
              <div className="flex items-center gap-2">
                <Code2 className="h-4 w-4 text-[#8CD3AE]" />
                <span className="font-mono text-xs font-medium text-[#E4EDE7]">
                  auditable_spec_{contract.contract_id.toLowerCase()}.py (Zero eval/exec)
                </span>
              </div>
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1.5 rounded-md border border-[#2E4840] bg-[#1C302A] px-2.5 py-1 text-xs font-medium text-[#DDE7E1] transition hover:bg-[#264139]"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-[#8CD3AE]" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? 'Copied' : 'Copy'}
              </button>
            </div>
            <pre className="flex-1 overflow-x-auto p-4 font-mono text-xs leading-relaxed text-[#E6ECE8]">
              <code>{contract.compiled_code}</code>
            </pre>
            <div className="border-t border-[#253B34] bg-[#101C19] px-4 py-2.5 text-xs text-[#9DB0A8]">
              Whitelisted declarative Rule IR executed across {formatCount(counts.total_lines)} rows in{' '}
              <span className="font-mono text-[#8CD3AE]">{audit_ms.toFixed(2)} ms</span> — never runs{' '}
              <code className="text-[#E4EDE7]">eval()</code> or <code className="text-[#E4EDE7]">exec()</code> on untrusted PDFs.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
