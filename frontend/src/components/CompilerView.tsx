import { useState } from 'react';
import { AlertTriangle, Check, CheckCircle2, Code2, Copy, FileText, Lock, ShieldCheck } from 'lucide-react';
import type { AuditRun } from '../types';
import { formatCount, formatINR } from '../utils/format';

interface Props {
  run: AuditRun;
  onRuleDecision?: (ruleId: string, status: 'APPROVED' | 'REJECTED') => Promise<void>;
}

export function CompilerView({ run, onRuleDecision }: Props) {
  const { contract, verification, audit_ms, counts } = run;
  const [copied, setCopied] = useState(false);
  const [busyRule, setBusyRule] = useState<string | null>(null);
  const [showSpec, setShowSpec] = useState(false);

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
  const conflictsCount = ruleIR.filter((r) => r.conflict_detected).length;
  const missingCount = ruleIR.filter((r) => r.missing_term).length;

  return (
    <div className="space-y-6">
      {/* Contract Metadata & Governance Header */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <span className="font-mono font-semibold text-slate-900">{contract.contract_id}</span>
              <span>·</span>
              <span>
                Term: {contract.effective_from || 'UNSPECIFIED'} → {contract.effective_to || 'UNSPECIFIED'}
              </span>
              <span>·</span>
              <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                <Lock className="h-3 w-3" /> {contract.ast_version || '2.1-strict-dsl-no-exec'}
              </span>
            </div>
            <h1 className="mt-1 font-serif text-2xl font-normal text-slate-900">{contract.contract_title}</h1>
            <p className="mt-0.5 text-xs text-slate-600">
              Vendor: <span className="font-medium text-slate-900">{contract.vendor_name}</span> · GSTIN:{' '}
              <span className="font-mono">{contract.vendor_gstin || 'UNSPECIFIED'}</span> · Category:{' '}
              <span className="font-mono">{contract.service_category || 'INDETERMINATE'}</span>
            </p>
          </div>

          <div
            className={`flex items-center gap-3 rounded-lg border px-4 py-3 ${
              verification.all_passed
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : 'border-amber-200 bg-amber-50 text-amber-900'
            }`}
          >
            {verification.all_passed ? (
              <ShieldCheck className="h-5 w-5 shrink-0" />
            ) : (
              <AlertTriangle className="h-5 w-5 shrink-0" />
            )}
            <div>
              <div className="text-sm font-semibold tabular">
                {verification.passed}/{verification.total} Verification Checks Passed
              </div>
              <div className="text-xs opacity-90">
                {pendingCount > 0
                  ? `${pendingCount} unresolved rule(s) paused · ${conflictsCount} conflicts · ${missingCount} missing`
                  : `Audited ${formatCount(counts.total_lines)} lines cleanly in ${audit_ms.toFixed(1)} ms`}
              </div>
            </div>
          </div>
        </div>

        {/* Prompt Injection Warning Banner */}
        {(contract.prompt_injection_flags?.length ?? 0) > 0 && (
          <div className="mt-4 rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-800">
            <strong>Security Containment Triggered:</strong> Suspicious directive(s) detected inside untrusted PDF text (
            <span className="font-mono">{contract.prompt_injection_flags?.join(', ')}</span>). Automated approval blocked.
          </div>
        )}

        {/* Verification Invariants */}
        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {verification.checks.map((chk) => (
            <div
              key={chk.name}
              className={`flex items-start gap-2 rounded-md border px-3 py-2 text-xs ${
                chk.passed
                  ? 'border-emerald-200 bg-emerald-50/40 text-slate-800'
                  : 'border-amber-200 bg-amber-50/60 text-amber-900'
              }`}
            >
              <CheckCircle2 className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${chk.passed ? 'text-emerald-600' : 'text-amber-600'}`} />
              <div className="min-w-0">
                <div className="font-medium">{chk.name}</div>
                <div className="line-clamp-2 text-[11px] text-slate-600" title={chk.detail}>
                  {chk.detail}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Inspectable Rulebook Table & Cards */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Compiled Rulebook (Inspectable Rule IR)</h2>
            <p className="text-xs text-slate-500">
              Unextracted, ambiguous, conflicting, or OCR-corrupt rules stay unresolved (<code className="font-mono">PENDING_APPROVAL</code>) and never generate silent claims.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowSpec((s) => !s)}
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Code2 className="h-3.5 w-3.5" /> {showSpec ? 'Hide Read-Only Spec' : 'View Read-Only Rule Spec'}
          </button>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {ruleIR.map((ir) => {
            const isPending = ir.approval_status === 'PENDING_APPROVAL';
            return (
              <div
                key={ir.rule_id}
                className={`flex flex-col justify-between rounded-md border p-3.5 text-xs ${
                  isPending ? 'border-amber-300 bg-amber-50/40' : 'border-slate-200 bg-slate-50/50'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white">
                      {ir.rule_id}
                    </span>
                    <div className="flex items-center gap-1">
                      {ir.amendment_id && (
                        <span className="rounded bg-blue-100 px-1.5 py-0.5 font-mono text-[10px] font-medium text-blue-800">
                          {ir.amendment_id}
                        </span>
                      )}
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[10px] font-semibold ${
                          isPending
                            ? 'bg-amber-600 text-white'
                            : ir.approval_status === 'REJECTED'
                            ? 'bg-slate-600 text-white'
                            : 'bg-emerald-100 text-emerald-800'
                        }`}
                      >
                        {ir.approval_status} · {(ir.confidence * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                  <div className="mt-2 font-semibold text-slate-900">{ir.title}</div>
                  <div className="mt-0.5 font-mono text-[10px] text-slate-500">
                    {ir.clause_id} (p.{ir.page}) · {ir.effective_from || 'No start'} → {ir.effective_to || 'No end'}
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {ir.explicit_zero_or_waived && (
                      <span className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                        Explicit Zero / Waived
                      </span>
                    )}
                    {ir.missing_term && (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[10px] text-amber-800">
                        Missing Clause Term
                      </span>
                    )}
                    {ir.conflict_detected && (
                      <span className="rounded bg-red-100 px-1.5 py-0.5 font-mono text-[10px] text-red-700">
                        Clause Conflict
                      </span>
                    )}
                    {ir.ocr_suspect && (
                      <span className="rounded bg-red-100 px-1.5 py-0.5 font-mono text-[10px] text-red-700">
                        OCR Suspect
                      </span>
                    )}
                  </div>
                  {ir.ambiguity_reason && (
                    <div className="mt-2 rounded border border-amber-200 bg-white p-2 text-[11px] text-amber-900">
                      {ir.ambiguity_reason}
                    </div>
                  )}
                  <pre className="mt-2 max-h-24 overflow-auto rounded border border-slate-200 bg-white p-2 font-mono text-[10px] text-slate-700">
                    {JSON.stringify(ir.normalized_spec, null, 1)}
                  </pre>
                </div>

                {onRuleDecision && (isPending || ir.approval_status === 'REJECTED') && !ir.missing_term && !ir.conflict_detected && !ir.ocr_suspect && (
                  <div className="mt-3 flex gap-2 border-t border-amber-200 pt-2.5">
                    <button
                      type="button"
                      disabled={busyRule === ir.rule_id}
                      onClick={() => handleRuleDecision(ir.rule_id, 'APPROVED')}
                      className="flex-1 rounded bg-emerald-700 py-1.5 text-[11px] font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                    >
                      Approve & Re-Audit
                    </button>
                    <button
                      type="button"
                      disabled={busyRule === ir.rule_id}
                      onClick={() => handleRuleDecision(ir.rule_id, 'REJECTED')}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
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

      {/* Optional Read-Only Audit Spec */}
      {showSpec && (
        <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900 text-slate-100">
          <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
            <span className="font-mono text-xs text-slate-300">
              read_only_audit_spec_{contract.contract_id.toLowerCase()}.py (Zero Runtime eval/exec)
            </span>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="overflow-x-auto p-4 font-mono text-xs leading-relaxed text-slate-200">
            <code>{contract.compiled_code}</code>
          </pre>
        </div>
      )}

      {/* Clauses & Rate Table */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-6">
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <FileText className="h-4 w-4 text-slate-600" /> Source Clause Provenance
          </div>
          <div className="space-y-2.5">
            {contract.clauses.map((cl) => (
              <div key={`${cl.clause_id}-${cl.rule_type}`} className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-900">
                    {cl.clause_id} — {cl.title}
                  </span>
                  <span className="font-mono text-[11px] text-slate-500">
                    {cl.document_name || 'contract.pdf'} · p.{cl.page}
                  </span>
                </div>
                <blockquote className="mt-1.5 border-l-2 border-slate-400 pl-2.5 italic text-slate-600">"{cl.quote}"</blockquote>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-6">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Extracted Rate Schedule</h2>
          {contract.contract_type === 'freight_3pl' ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 font-medium">Zone</th>
                    <th className="py-2 font-medium">Base (First Slab)</th>
                    <th className="py-2 font-medium">Addl Slab</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono tabular">
                  {Object.entries(contract.zone_rates).map(([z, r]) => (
                    <tr key={z}>
                      <td className="py-2 font-semibold text-slate-900">{z}</td>
                      <td className="py-2">{formatINR(r.base)}</td>
                      <td className="py-2">{formatINR(r.addl)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 font-medium">SKU</th>
                    <th className="py-2 font-medium">Description</th>
                    <th className="py-2 font-medium">Contract Rate</th>
                    <th className="py-2 font-medium">HSN</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 tabular">
                  {Object.entries(contract.sku_rates).map(([sku, info]) => (
                    <tr key={sku}>
                      <td className="py-2 font-mono font-semibold text-slate-900">{sku}</td>
                      <td className="py-2 text-slate-700">{info.name}</td>
                      <td className="py-2 font-mono">{formatINR(info.unit_rate)}</td>
                      <td className="py-2 font-mono text-slate-500">{info.hsn} ({info.gst_pct}%)</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
