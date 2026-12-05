import { useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  FolderSync,
  Loader2,
  Package,
  Play,
  RotateCcw,
  Truck,
  UploadCloud,
} from 'lucide-react';
import type { AuditRun, RunSummaryItem } from '../types';
import { formatCount, formatINR } from '../utils/format';

interface Props {
  run: AuditRun | null;
  runsHistory: RunSummaryItem[];
  loading: boolean;
  error: string | null;
  onRunDemo: (pack: 'freight_pack' | 'supply_pack') => Promise<void>;
  onResetDemo: () => Promise<void>;
  onUploadAudit: (params: {
    pdf: File;
    csv: File;
    useLlm: boolean;
    highValueThreshold: number;
    feeRatePct: number;
  }) => Promise<void>;
  onSelectRun: (runId: string) => Promise<void>;
  onStartGuidedDemo: () => void;
  onNavigate: (view: 'findings' | 'rulebook' | 'recovery') => void;
}

export function AuditWorkspaceView({
  run,
  runsHistory,
  loading,
  error,
  onRunDemo,
  onResetDemo,
  onUploadAudit,
  onSelectRun,
  onStartGuidedDemo,
  onNavigate,
}: Props) {
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [useLlm, setUseLlm] = useState(false);
  const [threshold, setThreshold] = useState(1500);
  const [feePct, setFeePct] = useState(20);
  const [dragActive, setDragActive] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const assignFiles = (files: FileList | null) => {
    if (!files) return;
    setLocalError(null);
    for (const f of Array.from(files)) {
      if (f.name.toLowerCase().endsWith('.pdf')) {
        if (f.size > 10 * 1024 * 1024) {
          setLocalError('PDF exceeds 10 MB upload safety limit.');
          return;
        }
        setPdfFile(f);
      } else if (f.name.toLowerCase().endsWith('.csv')) {
        if (f.size > 10 * 1024 * 1024) {
          setLocalError('CSV exceeds 10 MB upload safety limit.');
          return;
        }
        setCsvFile(f);
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pdfFile || !csvFile) {
      setLocalError('Upload both a signed Rate Contract (.pdf) and a Billing Register (.csv).');
      return;
    }
    setLocalError(null);
    await onUploadAudit({ pdf: pdfFile, csv: csvFile, useLlm, highValueThreshold: threshold, feeRatePct: feePct });
  };

  return (
    <div className="space-y-6">
      {/* Workflow Stepper Strip */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="font-serif text-2xl font-normal text-slate-900">Audit Execution Workspace</h1>
            <p className="text-xs text-slate-600">
              Upload Contract & Invoices → Validate Schema → Extract Rule IR → Resolve Ambiguities → Audit Lines → Export
            </p>
          </div>
          <button
            type="button"
            onClick={onStartGuidedDemo}
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            <Play className="h-3.5 w-3.5" /> Start Guided Demo
          </button>
        </div>

        {(error || localError) && (
          <div className="mt-4 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{localError || error}</span>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Live Client Upload Panel */}
        <form onSubmit={handleSubmit} className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Run Live Client Contract Audit</h2>
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[10px] text-slate-600">
              Max 10 MB · 50 PDF Pages · 25k CSV Rows
            </span>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              assignFiles(e.dataTransfer.files);
            }}
            className={`rounded-lg border-2 border-dashed p-6 text-center transition ${
              dragActive ? 'border-slate-900 bg-slate-50' : 'border-slate-300 bg-slate-50/50'
            }`}
          >
            <UploadCloud className="mx-auto h-7 w-7 text-slate-400" />
            <p className="mt-2 text-xs font-medium text-slate-700">
              Drag & drop Contract PDF and Billing CSV here, or select files below
            </p>
            <div className="mt-4 grid grid-cols-1 gap-3 text-left sm:grid-cols-2">
              <label className="block rounded-md border border-slate-200 bg-white p-3 text-xs">
                <span className="flex items-center gap-1.5 font-medium text-slate-700">
                  <FileText className="h-3.5 w-3.5 text-slate-500" />
                  Rate Contract (.pdf)
                </span>
                <input
                  type="file"
                  accept=".pdf"
                  onChange={(e) => assignFiles(e.target.files)}
                  className="mt-2 block w-full text-[11px] text-slate-500 file:mr-2 file:rounded file:border-0 file:bg-slate-900 file:px-2 file:py-1 file:text-[11px] file:text-white"
                />
                {pdfFile && <div className="mt-1 font-mono text-[10px] text-emerald-700">Ready: {pdfFile.name}</div>}
              </label>
              <label className="block rounded-md border border-slate-200 bg-white p-3 text-xs">
                <span className="flex items-center gap-1.5 font-medium text-slate-700">
                  <FileSpreadsheet className="h-3.5 w-3.5 text-slate-500" />
                  Billing Register (.csv)
                </span>
                <input
                  type="file"
                  accept=".csv"
                  onChange={(e) => assignFiles(e.target.files)}
                  className="mt-2 block w-full text-[11px] text-slate-500 file:mr-2 file:rounded file:border-0 file:bg-slate-900 file:px-2 file:py-1 file:text-[11px] file:text-white"
                />
                {csvFile && <div className="mt-1 font-mono text-[10px] text-emerald-700">Ready: {csvFile.name}</div>}
              </label>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="block text-xs">
              <span className="text-slate-600">Review Threshold (₹)</span>
              <input
                type="number"
                min={0}
                value={threshold}
                onChange={(e) => setThreshold(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
              />
            </label>
            <label className="block text-xs">
              <span className="text-slate-600">Recovery Fee Basis (%)</span>
              <input
                type="number"
                min={0}
                max={50}
                step={0.5}
                value={feePct}
                onChange={(e) => setFeePct(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
              />
            </label>
            <div className="flex items-end pb-1">
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={useLlm}
                  onChange={(e) => setUseLlm(e.target.checked)}
                  className="rounded border-slate-300"
                />
                Enable LLM Extractor (Needs Key)
              </label>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Compile Contract IR & Run Deterministic Audit
          </button>
        </form>

        {/* Isolated Synthetic Demo Console */}
        <div className="space-y-4 rounded-lg border border-amber-200 bg-amber-50/40 p-5 lg:col-span-5">
          <div className="flex items-center justify-between">
            <span className="rounded bg-amber-100 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-amber-800">
              Isolated Synthetic Demo Mode
            </span>
            <button
              type="button"
              disabled={loading}
              onClick={onResetDemo}
              className="inline-flex items-center gap-1 text-xs font-medium text-slate-700 hover:text-slate-900"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Reset Demo Runs
            </button>
          </div>
          <p className="text-xs leading-relaxed text-slate-700">
            Load deterministic synthetic packs without touching live uploaded audits. Simulated runs are explicitly labeled{' '}
            <code className="font-mono">SYNTHETIC_DEMO</code> across all reports.
          </p>

          <div className="space-y-2.5">
            <button
              type="button"
              disabled={loading}
              onClick={() => onRunDemo('freight_pack')}
              className="flex w-full items-center justify-between rounded-md border border-slate-200 bg-white p-3 text-left text-xs hover:border-slate-400"
            >
              <div className="flex items-center gap-2.5">
                <Truck className="h-4 w-4 text-slate-700" />
                <div>
                  <div className="font-semibold text-slate-900">Load GTA Road Freight Pack</div>
                  <div className="text-[11px] text-slate-500">1,206 consignments · SAC 996511 post-2025-09-22 GST</div>
                </div>
              </div>
              <span className="font-mono text-[11px] text-slate-600">Primary</span>
            </button>

            <button
              type="button"
              disabled={loading}
              onClick={() => onRunDemo('supply_pack')}
              className="flex w-full items-center justify-between rounded-md border border-slate-200 bg-white p-3 text-left text-xs hover:border-slate-400"
            >
              <div className="flex items-center gap-2.5">
                <Package className="h-4 w-4 text-slate-700" />
                <div>
                  <div className="font-semibold text-slate-900">Load Procurement PO Expansion Pack</div>
                  <div className="text-[11px] text-slate-500">300 packaging/steel POs · Rebates & 10+1 scheme</div>
                </div>
              </div>
              <span className="font-mono text-[11px] text-slate-600">Expansion</span>
            </button>
          </div>

          {run && (
            <div className="rounded-md border border-slate-200 bg-white p-3 text-xs">
              <div className="flex items-center gap-1.5 font-semibold text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5" /> Active Run Ready: {run.run_id}
              </div>
              <div className="mt-1 text-slate-600 tabular">
                {formatCount(run.counts.flagged_lines)} discrepancies · {run.counts.abstained_lines ?? 0} abstained ·{' '}
                {formatINR(run.economics.total_overcharge_caught)}
              </div>
              <div className="mt-2.5 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => onNavigate('rulebook')}
                  className="rounded border border-slate-300 px-2 py-1 text-[11px] font-medium hover:bg-slate-50"
                >
                  Review Rules
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate('findings')}
                  className="rounded border border-slate-300 px-2 py-1 text-[11px] font-medium hover:bg-slate-50"
                >
                  Inspect Findings
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate('recovery')}
                  className="rounded border border-slate-300 px-2 py-1 text-[11px] font-medium hover:bg-slate-50"
                >
                  Recovery Ledger
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Audit History Selector */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <FolderSync className="h-4 w-4 text-slate-600" /> Workspace Run History (Demo & Live Separated)
        </div>
        {runsHistory.length === 0 ? (
          <p className="text-xs text-slate-500">No runs persisted yet for this tenant.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 font-medium">Run ID</th>
                  <th className="py-2 font-medium">Origin</th>
                  <th className="py-2 font-medium">Source Label</th>
                  <th className="py-2 text-right font-medium">Discrepancies</th>
                  <th className="py-2 text-right font-medium">Realized</th>
                  <th className="py-2 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {runsHistory.map((item) => (
                  <tr key={item.run_id} className={run?.run_id === item.run_id ? 'bg-slate-50' : ''}>
                    <td className="py-2 font-mono text-slate-800">{item.run_id}</td>
                    <td className="py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-medium ${
                          item.is_demo ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'
                        }`}
                      >
                        {item.is_demo ? 'SYNTHETIC DEMO' : 'CLIENT LIVE'}
                      </span>
                    </td>
                    <td className="py-2 text-slate-700">{item.source_label}</td>
                    <td className="py-2 text-right font-mono tabular text-red-700">
                      {formatINR(item.economics?.total_overcharge_caught ?? 0)}
                    </td>
                    <td className="py-2 text-right font-mono tabular text-emerald-700">
                      {formatINR(item.economics?.realized_benefit_amount ?? 0)}
                    </td>
                    <td className="py-2 text-right">
                      <button
                        type="button"
                        onClick={() => onSelectRun(item.run_id)}
                        className="rounded border border-slate-300 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                      >
                        {run?.run_id === item.run_id ? 'Active' : 'Open'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
