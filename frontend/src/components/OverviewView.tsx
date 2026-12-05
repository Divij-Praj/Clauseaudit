import { AlertTriangle, ArrowRight, CheckCircle2, Clock, FileCheck2, IndianRupee, ShieldAlert } from 'lucide-react';
import type { AuditRun } from '../types';
import { formatCount, formatINR, formatPct } from '../utils/format';

interface Props {
  run: AuditRun;
  onNavigate: (view: 'workspace' | 'findings' | 'rulebook' | 'recovery' | 'reports' | 'settings') => void;
}

const PIPELINE_STAGES = [
  { key: 'CLAIM_DETECTED', label: 'Detected' },
  { key: 'CLAIM_VALIDATED', label: 'Validated' },
  { key: 'SUBMITTED', label: 'Disputed' },
  { key: 'VENDOR_ACCEPTED', label: 'Accepted' },
  { key: 'CN_ISSUED', label: 'CN Issued' },
  { key: 'BENEFIT_RECONCILED', label: 'Realized' },
];

export function OverviewView({ run, onNavigate }: Props) {
  const e = run.economics;
  const dp = run.dispute_pack;
  const stage = e.recovery_stage || 'CLAIM_DETECTED';
  const order = [
    'CLAIM_DETECTED',
    'CLAIM_VALIDATED',
    'SUBMITTED',
    'VENDOR_ACKNOWLEDGED',
    'VENDOR_ACCEPTED',
    'CN_ISSUED',
    'CN_UTILIZED',
    'CASH_REFUND_RECEIVED',
    'BENEFIT_RECONCILED',
    'FEE_INVOICED',
    'FEE_PAID',
  ];
  const currentIdx = Math.max(0, order.indexOf(stage));
  const maxCatOvercharge = Math.max(1, ...run.breakdown.map((b) => b.overcharge));

  return (
    <div className="space-y-6">
      {/* Executive Snapshot Header */}
      <div className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span className="font-mono font-semibold text-slate-800">{run.run_id}</span>
            <span>·</span>
            <span>{run.client.name}</span>
            <span>·</span>
            <span className="font-mono">{run.contract.contract_id}</span>
          </div>
          <h1 className="mt-1 font-serif text-2xl font-normal text-slate-900">
            {run.is_demo ? 'Simulated Contract Audit Summary (Synthetic Pack)' : 'Contract Audit & Recovery Summary'}
          </h1>
          <p className="mt-0.5 text-xs text-slate-600">
            {run.contract.contract_title} — {run.contract.vendor_name}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate('findings')}
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            Inspect Discrepancies <ArrowRight className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => onNavigate('recovery')}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Open Recovery Ledger
          </button>
        </div>
      </div>

      {/* Primary CFO Metric Grid (Strict Distinctions: Detected vs Disputed vs CN Issued vs Realized) */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Total Billed Audited</div>
          <div className="mt-1 font-mono text-2xl font-semibold tabular text-slate-900">{formatINR(e.total_billed)}</div>
          <div className="mt-1 text-xs text-slate-500 tabular">
            {formatCount(run.counts.total_lines)} lines · {run.audit_ms.toFixed(1)} ms rule evaluation
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Confirmed Discrepancies</div>
          <div className="mt-1 font-mono text-2xl font-semibold tabular text-red-700">
            {formatINR(e.total_overcharge_caught)}
          </div>
          <div className="mt-1 text-xs text-slate-600 tabular">
            {formatCount(run.counts.flagged_lines)} lines ({formatPct(e.leakage_pct)}) ·{' '}
            <span className="text-amber-700">{run.counts.abstained_lines ?? 0} pending/abstained</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Credit Notes Issued</div>
          <div className="mt-1 font-mono text-2xl font-semibold tabular text-slate-900">
            {formatINR(e.cn_issued_amount)}
          </div>
          <div className="mt-1 text-xs text-slate-500 tabular">
            Disputed pool: {formatINR(dp?.total_overcharge ?? 0)} · Outstanding: {formatINR(e.outstanding_balance ?? 0)}
          </div>
        </div>

        <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-emerald-800">Realized Benefit & Fee</div>
          <div className="mt-1 font-mono text-2xl font-semibold tabular text-emerald-700">
            {formatINR(e.realized_benefit_amount ?? e.cash_realized_amount)}
          </div>
          <div className="mt-1 text-xs text-emerald-800 tabular">
            Fee earned ({e.fee_rate_pct ?? 20}%): {formatINR(e.firm_contingency_earned)}
          </div>
        </div>
      </div>

      {/* Recovery Pipeline Lifecycle */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">Recovery Lifecycle Stage</h2>
          <span className="rounded bg-slate-100 px-2.5 py-0.5 font-mono text-xs font-medium text-slate-700">
            Current: {stage}
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {PIPELINE_STAGES.map((ps) => {
            const idx = order.indexOf(ps.key);
            const active = stage !== 'REVERSED' && currentIdx >= idx;
            return (
              <div
                key={ps.key}
                className={`flex items-center gap-2 rounded-md border px-3 py-2 text-xs ${
                  active
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : 'border-slate-200 bg-slate-50 text-slate-500'
                }`}
              >
                {active ? <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" /> : <Clock className="h-3.5 w-3.5 shrink-0" />}
                <span className="font-medium">{ps.label}</span>
              </div>
            );
          })}
        </div>
        {stage === 'REVERSED' && (
          <div className="mt-3 flex items-center gap-2 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            <AlertTriangle className="h-4 w-4" /> Latest ledger event recorded a claim reversal ({formatINR(e.reversed_amount ?? 0)} reversed).
          </div>
        )}
      </div>

      {/* Breakdown & Recent Audit Activity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-7">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Discrepancy Breakdown by Rule Category</h2>
            <span className="font-mono text-xs text-slate-500 tabular">
              Commercial {formatINR(e.commercial_overcharge ?? 0)} · Tax {formatINR(e.tax_overcharge ?? 0)}
            </span>
          </div>
          {run.breakdown.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">No discrepancies flagged in this batch.</div>
          ) : (
            <div className="space-y-3">
              {run.breakdown.map((b) => {
                const widthPct = Math.max(4, Math.round((b.overcharge / maxCatOvercharge) * 100));
                const isAbstain = b.status === 'UNABLE_TO_ESTABLISH';
                return (
                  <div key={b.status} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-800">
                        {b.label}{' '}
                        <span className="font-mono text-[11px] text-slate-500">({b.count} lines)</span>
                      </span>
                      <span className={`font-mono font-semibold tabular ${isAbstain ? 'text-amber-700' : 'text-slate-900'}`}>
                        {isAbstain ? 'Abstained (₹0 claimed)' : formatINR(b.overcharge)}
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className={`h-full rounded-full ${isAbstain ? 'bg-amber-500' : 'bg-slate-800'}`}
                        style={{ width: `${isAbstain ? 15 : widthPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Audit Activity & Governance</h2>
            <button
              type="button"
              onClick={() => onNavigate('rulebook')}
              className="text-xs font-medium text-slate-700 underline underline-offset-2 hover:text-slate-900"
            >
              Inspect Rulebook
            </button>
          </div>
          <div className="mb-3 grid grid-cols-2 gap-2 text-xs">
            <div className="flex items-center gap-2 rounded border border-slate-200 bg-slate-50 p-2.5">
              <FileCheck2 className="h-4 w-4 text-emerald-700" />
              <div>
                <div className="text-[11px] text-slate-500">Verifier Gate</div>
                <div className="font-mono font-semibold text-slate-900">
                  {run.verification.passed}/{run.verification.total} Checks
                </div>
              </div>
            </div>
            <div className="flex items-center gap-2 rounded border border-slate-200 bg-slate-50 p-2.5">
              {(run.counts.abstained_lines ?? 0) > 0 ? (
                <ShieldAlert className="h-4 w-4 text-amber-600" />
              ) : (
                <IndianRupee className="h-4 w-4 text-slate-700" />
              )}
              <div>
                <div className="text-[11px] text-slate-500">Pending Approvals</div>
                <div className="font-mono font-semibold text-slate-900">
                  {run.verification.pending_rule_approvals?.length ?? 0} Rule(s)
                </div>
              </div>
            </div>
          </div>

          <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
            {run.traces.slice(-8).reverse().map((tr) => (
              <div
                key={tr.trace_id}
                className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-[11px]"
              >
                <div className="min-w-0">
                  <span className="font-mono font-semibold text-slate-800">{tr.step}</span>
                  <span className="ml-1.5 text-slate-500">({tr.actor})</span>
                </div>
                <span className="shrink-0 font-mono text-slate-600">{tr.status}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
