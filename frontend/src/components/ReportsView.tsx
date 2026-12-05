import { AlertTriangle, BarChart3, Download, FileSpreadsheet } from 'lucide-react';
import { api } from '../api';
import type { AuditRun, BenchmarkSummary } from '../types';
import { formatINR } from '../utils/format';

interface Props {
  run: AuditRun;
  benchmarks: BenchmarkSummary | null;
}

export function ReportsView({ run, benchmarks }: Props) {
  const econ = run.economics;
  const rows = [
    { tier: 'Synthetic Regression (freight_pack)', block: benchmarks?.freight_pack },
    { tier: 'Synthetic Expansion (supply_pack)', block: benchmarks?.supply_pack },
    { tier: 'Held-Out Synthetic Seeds (10 months)', block: benchmarks?.heldout_10_months },
    { tier: 'Scripted Paraphrase + Amendment + Sec. 14', block: benchmarks?.unseen_template_generalization },
    { tier: 'Adversarial Edge Suite (Courier / Inj / OCR)', block: benchmarks?.adversarial_edge_cases },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="font-serif text-2xl font-normal text-slate-900">Financial Reports & Benchmark Disclosure</h1>
          <p className="text-xs text-slate-600">
            5-sheet formula-neutralized CA workbook + transparent validation metrics across synthetic and adversarial suites.
          </p>
        </div>
        <a
          href={api.exportUrl(run.run_id)}
          className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
        >
          <Download className="h-4 w-4" /> Download 5-Sheet Audit Workbook (.xlsx)
        </a>
      </div>

      {/* Accounting Summary */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <FileSpreadsheet className="h-4 w-4 text-slate-600" /> Active Run Financial Schedule ({run.data_origin})
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <table className="w-full text-left text-xs tabular">
            <tbody className="divide-y divide-slate-100">
              <tr>
                <td className="py-2 text-slate-600">Total Billed Audited</td>
                <td className="py-2 text-right font-mono font-semibold text-slate-900">{formatINR(econ.total_billed)}</td>
              </tr>
              <tr>
                <td className="py-2 text-slate-600">Contract Compliant Expected Total</td>
                <td className="py-2 text-right font-mono text-slate-800">{formatINR(econ.total_expected)}</td>
              </tr>
              <tr>
                <td className="py-2 text-slate-600">Commercial Rate Overcharges</td>
                <td className="py-2 text-right font-mono text-red-700">{formatINR(econ.commercial_overcharge ?? 0)}</td>
              </tr>
              <tr>
                <td className="py-2 text-slate-600">Statutory GST Mismatches (Sec. 14 / SAC)</td>
                <td className="py-2 text-right font-mono text-red-700">{formatINR(econ.tax_overcharge ?? 0)}</td>
              </tr>
            </tbody>
          </table>

          <table className="w-full text-left text-xs tabular">
            <tbody className="divide-y divide-slate-100">
              <tr>
                <td className="py-2 text-slate-600">Confirmed Discrepancy Pool</td>
                <td className="py-2 text-right font-mono font-semibold text-slate-900">{formatINR(econ.total_overcharge_caught)}</td>
              </tr>
              <tr>
                <td className="py-2 text-slate-600">Credit Notes Issued</td>
                <td className="py-2 text-right font-mono text-slate-900">{formatINR(econ.cn_issued_amount)}</td>
              </tr>
              <tr>
                <td className="py-2 text-slate-600">Verified Realized Benefit (Utilized + Cash)</td>
                <td className="py-2 text-right font-mono font-semibold text-emerald-700">
                  {formatINR(econ.realized_benefit_amount ?? econ.cash_realized_amount)}
                </td>
              </tr>
              <tr>
                <td className="py-2 text-slate-600">Earned Firm Fee ({econ.fee_rate_pct ?? 20}% on Realized)</td>
                <td className="py-2 text-right font-mono font-semibold text-emerald-700">{formatINR(econ.firm_contingency_earned)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      {/* Honest Benchmark Report */}
      <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <BarChart3 className="h-4 w-4 text-slate-600" /> Honest Benchmark Tiers (Synthetic vs Real Pilot)
          </div>
          {benchmarks?.real_world_pilot && (
            <span className="rounded bg-amber-100 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-amber-800">
              Real Pilot: 0 Invoices Evaluated (Pending)
            </span>
          )}
        </div>

        {benchmarks?.validation_disclosure && (
          <div className="flex items-start gap-2 rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{benchmarks.validation_disclosure}</span>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs tabular">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 font-medium">Evaluation Suite</th>
                <th className="py-2 text-right font-medium">Rows</th>
                <th className="py-2 text-right font-medium">Precision</th>
                <th className="py-2 text-right font-medium">Recall</th>
                <th className="py-2 text-right font-medium">FPR / FNR</th>
                <th className="py-2 text-right font-medium">Abstain Cov.</th>
                <th className="py-2 text-right font-medium">Cond. Acc.</th>
                <th className="py-2 text-right font-medium">MAE ₹</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map(({ tier, block }) => (
                <tr key={tier}>
                  <td className="py-2 font-medium text-slate-800">{tier}</td>
                  <td className="py-2 text-right font-mono">{block?.records ?? '—'}</td>
                  <td className="py-2 text-right font-mono">{block?.precision != null ? `${(block.precision * 100).toFixed(1)}%` : '—'}</td>
                  <td className="py-2 text-right font-mono">{block?.recall != null ? `${(block.recall * 100).toFixed(1)}%` : '—'}</td>
                  <td className="py-2 text-right font-mono">
                    {block?.false_positive_rate != null
                      ? `${(block.false_positive_rate * 100).toFixed(1)}% / ${((block.false_negative_rate ?? 0) * 100).toFixed(1)}%`
                      : '—'}
                  </td>
                  <td className="py-2 text-right font-mono">
                    {block?.abstention_coverage != null ? `${(block.abstention_coverage * 100).toFixed(1)}%` : '—'}
                  </td>
                  <td className="py-2 text-right font-mono">
                    {block?.conditional_accuracy_non_abstained != null
                      ? `${(block.conditional_accuracy_non_abstained * 100).toFixed(1)}%`
                      : '—'}
                  </td>
                  <td className="py-2 text-right font-mono">
                    {block?.monetary_mae_inr != null ? `₹${block.monetary_mae_inr.toFixed(2)}` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
