import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Building2,
  CheckCircle2,
  Code2,
  FileSpreadsheet,
  FileUp,
  IndianRupee,
  Loader2,
  Package,
  Scale,
  ShieldCheck,
  Sparkles,
  Truck,
  Upload,
} from 'lucide-react';
import { api, type ApiKeys } from './api';
import { CompilerView } from './components/CompilerView';
import { DisputesView } from './components/DisputesView';
import { EngineDrawer } from './components/EngineDrawer';
import { FindingsWorkbench } from './components/FindingsWorkbench';
import type { AuditRun, BenchmarkSummary, ClientInfo, HealthStatus } from './types';
import { formatCount, formatINR, formatPct } from './utils/format';

type Tab = 'findings' | 'compiler' | 'disputes';

export function App() {
  const [clients, setClients] = useState<ClientInfo[]>([
    { client_id: 'vedic-naturals', name: 'Vedic Naturals D2C Pvt Ltd', gstin: '08AABCV2910M1Z4' },
    { client_id: 'bharat-auto', name: 'Bharat Precision Auto Components', gstin: '27AABCB8821K1Z9' },
  ]);
  const [clientId, setClientId] = useState<string>('vedic-naturals');
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [benchmarks, setBenchmarks] = useState<BenchmarkSummary | null>(null);
  const [run, setRun] = useState<AuditRun | null>(null);
  const [tab, setTab] = useState<Tab>('findings');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [showUpload, setShowUpload] = useState(false);
  const [useLlm, setUseLlm] = useState(false);
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [keys, setKeys] = useState<ApiKeys>(() => {
    try {
      const saved = sessionStorage.getItem('clauseaudit_keys');
      return saved ? (JSON.parse(saved) as ApiKeys) : {};
    } catch {
      return {};
    }
  });

  const handleKeysChange = (next: ApiKeys) => {
    setKeys(next);
    try {
      sessionStorage.setItem('clauseaudit_keys', JSON.stringify(next));
    } catch {
      /* ignore */
    }
  };

  const loadLatest = useCallback(async (cid: string) => {
    setError(null);
    try {
      const existing = await api.latestRun(cid);
      if (existing) {
        setRun(existing);
        return;
      }
      // Auto-bootstrap realistic sample pack so the user never lands on an empty dashboard
      const pack = cid === 'bharat-auto' ? 'supply_pack' : 'freight_pack';
      const demo = await api.runDemo({ pack, client_id: cid, use_llm: false, high_value_threshold: 1000 });
      setRun(demo);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load audit run');
    }
  }, []);

  useEffect(() => {
    api.health().then(setHealth).catch(() => null);
    api.benchmarks().then(setBenchmarks).catch(() => null);
    api
      .clients()
      .then((res) => {
        if (res.clients.length) setClients(res.clients);
      })
      .catch(() => null);
  }, []);

  useEffect(() => {
    loadLatest(clientId);
  }, [clientId, loadLatest]);

  const handleRunDemo = async (pack: 'freight_pack' | 'supply_pack') => {
    const targetClient = pack === 'freight_pack' ? 'vedic-naturals' : 'bharat-auto';
    if (clientId !== targetClient) setClientId(targetClient);
    setLoading(true);
    setError(null);
    try {
      const res = await api.runDemo(
        { pack, client_id: targetClient, use_llm: useLlm, high_value_threshold: 1000 },
        keys,
      );
      setRun(res);
      setTab('findings');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Demo audit failed');
    } finally {
      setLoading(false);
    }
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pdfFile || !csvFile) {
      setError('Select both a Rate Contract PDF and a Billing CSV.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append('client_id', clientId);
      fd.append('use_llm', String(useLlm));
      fd.append('high_value_threshold', '1000');
      fd.append('contract_pdf', pdfFile);
      fd.append('billing_csv', csvFile);
      const res = await api.uploadAudit(fd, keys);
      setRun(res);
      setShowUpload(false);
      setTab('findings');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload audit failed');
    } finally {
      setLoading(false);
    }
  };

  const refreshActiveRun = async () => {
    const fresh = await api.latestRun(clientId);
    if (fresh) setRun(fresh);
  };

  const handleDecision = async (findingId: string, decision: string) => {
    await api.saveDecision(findingId, decision);
    await refreshActiveRun();
  };

  const handleInvestigate = async (findingId: string) => {
    await api.investigateFinding(findingId, useLlm, keys);
    await refreshActiveRun();
  };

  const handleDispatch = async (channel: string, webhookUrl: string) => {
    if (!run) return;
    await api.dispatchDispute(run.run_id, channel, webhookUrl);
    await refreshActiveRun();
  };

  const handleVendorReply = async (text: string) => {
    if (!run) return;
    await api.submitVendorReply(run.run_id, text, useLlm, keys);
    await refreshActiveRun();
  };

  const handleRuleDecision = async (ruleId: string, status: 'APPROVED' | 'REJECTED') => {
    if (!run) return;
    const res = await api.decideRuleIR(run.run_id, ruleId, status);
    setRun(res.run);
  };

  const handleReconcile = async (settlementRef: string) => {
    if (!run) return;
    await api.reconcileDispute(run.run_id, settlementRef);
    await refreshActiveRun();
  };

  return (
    <div className="min-h-screen bg-[#F7F5F0] pb-24 text-[#14231F] md:pb-12">
      {/* Masthead */}
      <header className="border-b border-[#E3DDD1] bg-white/90 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#1F4D3F] text-[#F7F5F0] shadow-xs">
              <Scale className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-serif text-xl tracking-tight text-[#14231F]">ClauseAudit</span>
                <span className="hidden rounded-full bg-[#EFEBE2] px-2 py-0.5 font-mono text-[10px] font-medium text-[#5A6560] sm:inline-block">
                  20% ON REALIZED RECOVERY
                </span>
              </div>
              <p className="text-[11px] text-[#5A6560]">
                Rule-IR Logistics & Freight Billing Recovery Firm (Procurement Expansion Ready)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Client Entity Selector */}
            <div className="flex items-center gap-1.5 rounded-lg border border-[#DDD6C8] bg-[#FAF8F4] px-2.5 py-1.5 text-xs">
              <Building2 className="h-3.5 w-3.5 text-[#5A6560]" />
              <select
                aria-label="Client entity selector"
                value={clientId}
                onChange={(e) => setClientId(e.target.value)}
                className="bg-transparent font-medium text-[#14231F] focus:outline-none"
              >
                {clients.map((c) => (
                  <option key={c.client_id} value={c.client_id}>
                    {c.name} ({c.gstin.slice(0, 6)}…)
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#DDD6C8] bg-white px-3 py-1.5 text-xs font-medium text-[#14231F] transition hover:bg-[#FAF8F4]"
            >
              <Activity className="h-3.5 w-3.5 text-[#1F4D3F]" />
              <span>Engine & Proof</span>
              {benchmarks?.heldout_10_months && (
                <span className="hidden rounded bg-[#EAF3EC] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#1F4D3F] sm:inline">
                  {(benchmarks.heldout_10_months.status_accuracy * 100).toFixed(0)}% / 10k
                </span>
              )}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 pt-6 sm:px-6">
        {/* Compact Action Launch Bar */}
        <section className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs sm:p-5">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <div className="flex flex-wrap items-center gap-2 text-xs text-[#5A6560]">
                <span className="font-mono font-medium text-[#1F4D3F]">
                  {run ? run.source_label : 'Ready'}
                </span>
                {run?.answer_key.available && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#EAF3EC] px-2 py-0.5 font-mono text-[11px] font-medium text-[#1F4D3F]">
                    <CheckCircle2 className="h-3 w-3" />
                    Ground-Truth {(run.answer_key.status_accuracy * 100).toFixed(1)}% · {run.answer_key.false_alarms} False Alarms
                  </span>
                )}
              </div>
              <h1 className="mt-1 font-serif text-2xl font-normal text-[#14231F] sm:text-3xl">
                {run
                  ? `${formatINR(run.economics.total_overcharge_caught)} recoverable leakage caught in ${run.audit_ms.toFixed(1)} ms.`
                  : 'Turn signed vendor PDFs into verified recovery schedules.'}
              </h1>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={loading}
                onClick={() => handleRunDemo('freight_pack')}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                  run?.contract.contract_type === 'freight_3pl'
                    ? 'bg-[#14231F] text-white'
                    : 'border border-[#DDD6C8] bg-[#FAF8F4] text-[#14231F] hover:bg-[#EFEBE2]'
                }`}
              >
                {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Truck className="h-3.5 w-3.5" />}
                GTA Freight (1,206 AWBs)
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleRunDemo('supply_pack')}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                  run?.contract.contract_type === 'supply_material'
                    ? 'bg-[#14231F] text-white'
                    : 'border border-[#DDD6C8] bg-[#FAF8F4] text-[#14231F] hover:bg-[#EFEBE2]'
                }`}
              >
                {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Package className="h-3.5 w-3.5" />}
                Procurement Expansion (300 POs)
              </button>
              <button
                type="button"
                onClick={() => setShowUpload((s) => !s)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#1F4D3F] bg-[#F1F6F2] px-3.5 py-2 text-xs font-semibold text-[#1F4D3F] transition hover:bg-[#E1EFE6]"
              >
                <FileUp className="h-3.5 w-3.5" />
                Upload PDF + CSV
              </button>
            </div>
          </div>

          {showUpload && (
            <form
              onSubmit={handleUploadSubmit}
              className="mt-4 grid grid-cols-1 gap-3 rounded-lg border border-[#DDD6C8] bg-[#FAF8F4] p-4 sm:grid-cols-12 sm:items-end"
            >
              <div className="sm:col-span-4">
                <label className="mb-1 block text-xs font-medium text-[#14231F]">Rate Contract PDF</label>
                <input
                  type="file"
                  accept=".pdf"
                  onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
                  className="block w-full text-xs text-[#5A6560] file:mr-2 file:rounded file:border-0 file:bg-[#14231F] file:px-2.5 file:py-1.5 file:text-xs file:font-medium file:text-white"
                />
              </div>
              <div className="sm:col-span-4">
                <label className="mb-1 block text-xs font-medium text-[#14231F]">Billing Register CSV</label>
                <input
                  type="file"
                  accept=".csv"
                  onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
                  className="block w-full text-xs text-[#5A6560] file:mr-2 file:rounded file:border-0 file:bg-[#14231F] file:px-2.5 file:py-1.5 file:text-xs file:font-medium file:text-white"
                />
              </div>
              <div className="flex items-center gap-2 sm:col-span-2">
                <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-[#38453F]">
                  <input
                    type="checkbox"
                    checked={useLlm}
                    onChange={(e) => setUseLlm(e.target.checked)}
                    className="rounded border-[#DDD6C8]"
                  />
                  <Sparkles className="h-3.5 w-3.5 text-[#1F4D3F]" />
                  Claude AST
                </label>
              </div>
              <div className="sm:col-span-2">
                <button
                  type="submit"
                  disabled={loading}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#1F4D3F] px-3 py-2 text-xs font-semibold text-white hover:bg-[#16382D] disabled:opacity-50"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Audit Now
                </button>
              </div>
            </form>
          )}

          {error && (
            <div className="mt-3 rounded-lg border border-[#E6C5B8] bg-[#FDF4F0] px-3.5 py-2 text-xs text-[#B4532A]">
              {error}
            </div>
          )}
        </section>

        {/* 4 Executive Metrics */}
        {run && (
          <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
              <div className="text-[11px] font-medium uppercase tracking-wider text-[#5A6560]">
                Overcharge Caught
              </div>
              <div className="mt-1 font-mono text-2xl font-semibold tabular text-[#B4532A]">
                {formatINR(run.economics.total_overcharge_caught)}
              </div>
              <div className="mt-1 text-xs text-[#5A6560] tabular">
                {formatCount(run.counts.flagged_lines)}/{formatCount(run.counts.total_lines)} lines ·{' '}
                {formatPct(run.economics.leakage_pct)} of {formatINR(run.economics.total_billed, true)}
              </div>
            </div>

            <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
              <div className="text-[11px] font-medium uppercase tracking-wider text-[#5A6560]">
                Client Net Savings (80%)
              </div>
              <div className="mt-1 font-mono text-2xl font-semibold tabular text-[#1F4D3F]">
                {formatINR(run.economics.client_net_savings_80pct)}
              </div>
              <div className="mt-1 text-xs text-[#5A6560]">
                Zero upfront SaaS retainer fee
              </div>
            </div>

            <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
              <div className="text-[11px] font-medium uppercase tracking-wider text-[#5A6560]">
                Firm Fee on Realized Cash (20%)
              </div>
              <div className="mt-1 font-mono text-2xl font-semibold tabular text-[#14231F]">
                {formatINR(run.economics.firm_contingency_earned)}
              </div>
              <div className="mt-1 text-xs text-[#1F4D3F] tabular">
                Potential 20%: {formatINR(run.economics.firm_contingency_20pct)} · Stage: {run.economics.recovery_stage || 'VALIDATED'}
              </div>
            </div>

            <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
              <div className="text-[11px] font-medium uppercase tracking-wider text-[#5A6560]">
                Verification & Speed
              </div>
              <div className="mt-1 flex items-center gap-1.5 font-mono text-2xl font-semibold tabular text-[#1F4D3F]">
                <ShieldCheck className="h-5 w-5" />
                {run.verification.passed}/{run.verification.total}
              </div>
              <div className="mt-1 text-xs text-[#5A6560] tabular">
                {run.audit_ms.toFixed(1)} ms math audit · {run.llm_calls} LLM runtime calls
              </div>
            </div>
          </section>
        )}

        {/* Desktop Tabs */}
        {run && (
          <nav className="hidden border-b border-[#DDD6C8] md:flex md:items-center md:gap-6">
            <button
              type="button"
              onClick={() => setTab('findings')}
              className={`inline-flex items-center gap-2 border-b-2 pb-3 text-sm font-medium transition ${
                tab === 'findings'
                  ? 'border-[#1F4D3F] text-[#14231F]'
                  : 'border-transparent text-[#5A6560] hover:text-[#14231F]'
              }`}
            >
              <FileSpreadsheet className="h-4 w-4" />
              Overcharges & Proof ({formatCount(run.counts.flagged_lines)})
            </button>
            <button
              type="button"
              onClick={() => setTab('compiler')}
              className={`inline-flex items-center gap-2 border-b-2 pb-3 text-sm font-medium transition ${
                tab === 'compiler'
                  ? 'border-[#1F4D3F] text-[#14231F]'
                  : 'border-transparent text-[#5A6560] hover:text-[#14231F]'
              }`}
            >
              <Code2 className="h-4 w-4" />
              Compiled Rules (Contract-to-Code)
            </button>
            <button
              type="button"
              onClick={() => setTab('disputes')}
              className={`inline-flex items-center gap-2 border-b-2 pb-3 text-sm font-medium transition ${
                tab === 'disputes'
                  ? 'border-[#1F4D3F] text-[#14231F]'
                  : 'border-transparent text-[#5A6560] hover:text-[#14231F]'
              }`}
            >
              <IndianRupee className="h-4 w-4" />
              Debit Notes & Credit Recovery
            </button>
          </nav>
        )}

        {/* Active View Content */}
        {run && tab === 'findings' && (
          <FindingsWorkbench
            run={run}
            onDecision={handleDecision}
            onInvestigate={handleInvestigate}
          />
        )}
        {run && tab === 'compiler' && <CompilerView run={run} onRuleDecision={handleRuleDecision} />}
        {run && tab === 'disputes' && (
          <DisputesView
            run={run}
            onDispatch={handleDispatch}
            onVendorReply={handleVendorReply}
            onReconcile={handleReconcile}
          />
        )}
      </main>

      {/* Mobile Sticky Bottom Navigation */}
      {run && (
        <nav className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-4 border-t border-[#E3DDD1] bg-white/95 py-2 backdrop-blur-md md:hidden">
          <button
            type="button"
            onClick={() => setTab('findings')}
            className={`flex flex-col items-center gap-0.5 text-[11px] font-medium ${
              tab === 'findings' ? 'text-[#1F4D3F]' : 'text-[#5A6560]'
            }`}
          >
            <FileSpreadsheet className="h-4 w-4" />
            <span>Proofs</span>
          </button>
          <button
            type="button"
            onClick={() => setTab('compiler')}
            className={`flex flex-col items-center gap-0.5 text-[11px] font-medium ${
              tab === 'compiler' ? 'text-[#1F4D3F]' : 'text-[#5A6560]'
            }`}
          >
            <Code2 className="h-4 w-4" />
            <span>Compiled</span>
          </button>
          <button
            type="button"
            onClick={() => setTab('disputes')}
            className={`flex flex-col items-center gap-0.5 text-[11px] font-medium ${
              tab === 'disputes' ? 'text-[#1F4D3F]' : 'text-[#5A6560]'
            }`}
          >
            <IndianRupee className="h-4 w-4" />
            <span>Recover</span>
          </button>
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            className="flex flex-col items-center gap-0.5 text-[11px] font-medium text-[#5A6560]"
          >
            <Activity className="h-4 w-4" />
            <span>Engine</span>
          </button>
        </nav>
      )}

      <EngineDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        run={run}
        benchmarks={benchmarks}
        health={health}
        keys={keys}
        onKeysChange={handleKeysChange}
      />
    </div>
  );
}

export default App;
