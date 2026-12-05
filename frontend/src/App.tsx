import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Building2,
  ChevronLeft,
  ChevronRight,
  FileSearch,
  FolderUp,
  IndianRupee,
  LayoutDashboard,
  Play,
  Scale,
  Settings,
  X,
} from 'lucide-react';
import { api, type ApiKeys } from './api';
import { AuditWorkspaceView } from './components/AuditWorkspaceView';
import { CompilerView } from './components/CompilerView';
import { DisputesView } from './components/DisputesView';
import { FindingsWorkbench } from './components/FindingsWorkbench';
import { OverviewView } from './components/OverviewView';
import { ReportsView } from './components/ReportsView';
import { SettingsView } from './components/SettingsView';
import type { AuditRun, BenchmarkSummary, ClientInfo, HealthStatus, RunSummaryItem } from './types';

type ViewKey = 'overview' | 'workspace' | 'findings' | 'rulebook' | 'recovery' | 'reports' | 'settings';

const NAV_ITEMS: Array<{ key: ViewKey; label: string; icon: typeof LayoutDashboard }> = [
  { key: 'overview', label: 'Overview', icon: LayoutDashboard },
  { key: 'workspace', label: 'Audit Workspace', icon: FolderUp },
  { key: 'findings', label: 'Findings & Evidence', icon: FileSearch },
  { key: 'rulebook', label: 'Contracts & Rulebook', icon: BookOpen },
  { key: 'recovery', label: 'Disputes & Recovery', icon: IndianRupee },
  { key: 'reports', label: 'Reports & Exports', icon: BarChart3 },
  { key: 'settings', label: 'Settings', icon: Settings },
];

const GUIDED_TOUR_STEPS: Array<{ title: string; detail: string; view: ViewKey }> = [
  {
    title: '1. The Billing Leakage Problem',
    detail: 'D2C brands & logistics buyers overpay 2–3% monthly across 1,000+ freight invoices because manual checks miss volumetric & surcharge drift.',
    view: 'overview',
  },
  {
    title: '2. Contract & Billing Data Intake',
    detail: 'Select or upload a signed PDF Rate Agreement and monthly Billing CSV (isolated Demo vs Live client workspace).',
    view: 'workspace',
  },
  {
    title: '3. Rule IR Extraction',
    detail: 'Contracts compile into schema-validated Rule IR nodes citing clause, page, effective term, and amendment precedence — zero dynamic exec().',
    view: 'rulebook',
  },
  {
    title: '4. Ambiguity Validation Gate',
    detail: 'Missing annexures, OCR corruption, conflicting rates, or unestablished GST Sec. 14 dates pause cleanly as PENDING_APPROVAL / ABSTAIN.',
    view: 'rulebook',
  },
  {
    title: '5. Deterministic Line Audit',
    detail: 'Approved Rule IR runs deterministically with Decimal math across 1,206 consignments in tens of milliseconds.',
    view: 'overview',
  },
  {
    title: '6. Discrepancy Discovery',
    detail: 'Filter confirmed overcharges vs abstained lines and sort by highest rupee exposure.',
    view: 'findings',
  },
  {
    title: '7. Forensic Evidence Inspection',
    detail: 'Click any flagged row to inspect verbatim clause quote, commercial vs statutory tax calculation trace, and dated CBIC discovery notes.',
    view: 'findings',
  },
  {
    title: '8. Dispute Pack Generation',
    detail: 'Review consolidated debit schedules, export formula-neutralized 5-sheet CA workbooks, and prepare English/Hindi vendor notices.',
    view: 'recovery',
  },
  {
    title: '9. 12-Stage Recovery Lifecycle',
    detail: 'Track CN Issued separately from Cash Realized & Reconciled Benefit — fee becomes earned only upon verified utilization/refund.',
    view: 'recovery',
  },
];

export function App() {
  const [clients, setClients] = useState<ClientInfo[]>([
    { client_id: 'vedic-naturals', name: 'Vedic Naturals D2C Pvt Ltd', gstin: '08AABCV2910M1Z4' },
    { client_id: 'bharat-auto', name: 'Bharat Precision Auto Components', gstin: '27AABCB8821K1Z9' },
  ]);
  const [clientId, setClientId] = useState<string>('vedic-naturals');
  const [view, setView] = useState<ViewKey>('overview');
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [benchmarks, setBenchmarks] = useState<BenchmarkSummary | null>(null);
  const [run, setRun] = useState<AuditRun | null>(null);
  const [runsHistory, setRunsHistory] = useState<RunSummaryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tourStep, setTourStep] = useState<number | null>(null);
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

  const refreshHistory = useCallback(async (cid: string) => {
    try {
      const res = await api.listRuns(cid, true, keys);
      setRunsHistory(res.runs);
    } catch {
      /* ignore */
    }
  }, [keys]);

  const loadLatestOrDemo = useCallback(
    async (cid: string) => {
      setError(null);
      try {
        const existing = await api.latestRun(cid, undefined, keys);
        if (existing) {
          setRun(existing);
        } else {
          const pack = cid === 'bharat-auto' ? 'supply_pack' : 'freight_pack';
          const demo = await api.runDemo({ pack, client_id: cid, use_llm: false, high_value_threshold: 1500 }, keys);
          setRun(demo);
        }
        await refreshHistory(cid);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to load workspace run');
      }
    },
    [keys, refreshHistory],
  );

  useEffect(() => {
    api.health().then(setHealth).catch(() => null);
    api.benchmarks().then(setBenchmarks).catch(() => null);
    api
      .clients(keys)
      .then((res) => {
        if (res.clients.length) setClients(res.clients);
      })
      .catch(() => null);
  }, []);

  useEffect(() => {
    loadLatestOrDemo(clientId);
  }, [clientId, loadLatestOrDemo]);

  const refreshActiveRun = async () => {
    if (!run) return;
    const fresh = await api.loadRun(run.run_id, clientId, keys);
    setRun(fresh);
    await refreshHistory(clientId);
  };

  const handleRunDemo = async (pack: 'freight_pack' | 'supply_pack') => {
    const targetClient = pack === 'freight_pack' ? 'vedic-naturals' : 'bharat-auto';
    if (clientId !== targetClient) setClientId(targetClient);
    setLoading(true);
    setError(null);
    try {
      const res = await api.runDemo({ pack, client_id: targetClient, use_llm: false, high_value_threshold: 1500 }, keys);
      setRun(res);
      await refreshHistory(targetClient);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Demo run failed');
    } finally {
      setLoading(false);
    }
  };

  const handleResetDemo = async () => {
    setLoading(true);
    setError(null);
    try {
      await api.resetDemo(clientId, keys);
      const pack = clientId === 'bharat-auto' ? 'supply_pack' : 'freight_pack';
      const fresh = await api.runDemo({ pack, client_id: clientId, use_llm: false, high_value_threshold: 1500 }, keys);
      setRun(fresh);
      await refreshHistory(clientId);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to reset demo runs');
    } finally {
      setLoading(false);
    }
  };

  const handleUploadAudit = async (params: {
    pdf: File;
    csv: File;
    useLlm: boolean;
    highValueThreshold: number;
    feeRatePct: number;
  }) => {
    setLoading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append('client_id', clientId);
      fd.append('use_llm', String(params.useLlm));
      fd.append('high_value_threshold', String(params.highValueThreshold));
      fd.append('fee_rate_pct', String(params.feeRatePct));
      fd.append('contract_pdf', params.pdf);
      fd.append('billing_csv', params.csv);
      const res = await api.uploadAudit(fd, clientId, keys);
      setRun(res);
      await refreshHistory(clientId);
      setView('rulebook');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Upload audit failed');
    } finally {
      setLoading(false);
    }
  };

  const handleSelectRun = async (runId: string) => {
    setLoading(true);
    setError(null);
    try {
      const loaded = await api.loadRun(runId, clientId, keys);
      setRun(loaded);
      setView('overview');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load selected run');
    } finally {
      setLoading(false);
    }
  };

  const handleDecision = async (findingId: string, decision: string) => {
    await api.saveDecision(findingId, decision, clientId, keys);
    await refreshActiveRun();
  };

  const handleInvestigate = async (findingId: string) => {
    await api.investigateFinding(findingId, false, clientId, keys);
    await refreshActiveRun();
  };

  const handleRuleDecision = async (ruleId: string, approvalStatus: 'APPROVED' | 'REJECTED') => {
    if (!run) return;
    const res = await api.decideRuleIR(run.run_id, ruleId, approvalStatus, clientId, keys);
    setRun(res.run);
    await refreshHistory(clientId);
  };

  const handleDispatch = async (channel: string, webhookUrl: string) => {
    if (!run) return;
    await api.dispatchDispute(run.run_id, channel, webhookUrl, clientId, keys);
    await refreshActiveRun();
  };

  const handleVendorReply = async (text: string) => {
    if (!run) return;
    await api.submitVendorReply(run.run_id, text, false, clientId, keys);
    await refreshActiveRun();
  };

  const handleRecordEvent = async (params: {
    event_type: string;
    amount: number;
    reference_no: string;
    note: string;
  }) => {
    if (!run) return;
    await api.recordRecoveryEvent({ run_id: run.run_id, ...params }, clientId, keys);
    await refreshActiveRun();
  };

  const startGuidedDemo = () => {
    setTourStep(0);
    setView(GUIDED_TOUR_STEPS[0].view);
  };

  const goTour = (nextIdx: number) => {
    if (nextIdx < 0 || nextIdx >= GUIDED_TOUR_STEPS.length) {
      setTourStep(null);
      return;
    }
    setTourStep(nextIdx);
    setView(GUIDED_TOUR_STEPS[nextIdx].view);
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop Left Navigation Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-slate-900 text-slate-100 md:flex">
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-emerald-600 text-white">
            <Scale className="h-4 w-4" />
          </div>
          <div>
            <div className="font-serif text-lg leading-tight tracking-tight text-white">ClauseAudit</div>
            <div className="font-mono text-[10px] text-slate-400">FinOps Recovery Desk</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3" aria-label="Primary Navigation">
          {NAV_ITEMS.map(({ key, label, icon: Icon }) => {
            const active = view === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setView(key)}
                className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium transition ${
                  active ? 'bg-slate-800 text-white' : 'text-slate-300 hover:bg-slate-800/60 hover:text-white'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-4">
          <button
            type="button"
            onClick={startGuidedDemo}
            className="flex w-full items-center justify-center gap-1.5 rounded-md bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Play className="h-3.5 w-3.5" /> Start Guided Demo
          </button>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col pb-20 md:pb-0">
        {/* Top Utility Header */}
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex items-center gap-2 md:hidden">
                <Scale className="h-5 w-5 text-slate-900" />
                <span className="font-serif text-lg text-slate-900">ClauseAudit</span>
              </div>
              {run?.is_demo && (
                <div className="inline-flex items-center gap-1.5 rounded border border-amber-300 bg-amber-50 px-2.5 py-1 text-[11px] font-semibold text-amber-900">
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                  DEMO MODE · SYNTHETIC DATA
                </div>
              )}
              {run && !run.is_demo && (
                <span className="rounded bg-emerald-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-emerald-800">
                  LIVE CLIENT UPLOAD
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1.5 rounded-md border border-slate-300 bg-slate-50 px-2.5 py-1.5 text-xs">
                <Building2 className="h-3.5 w-3.5 text-slate-500" />
                <select
                  aria-label="Select tenant organization"
                  value={clientId}
                  onChange={(e) => setClientId(e.target.value)}
                  className="bg-transparent font-medium text-slate-800 focus:outline-none"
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
                onClick={startGuidedDemo}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 md:hidden"
              >
                <Play className="h-3.5 w-3.5" /> Guided Demo
              </button>
            </div>
          </div>

          {/* Interactive Guided Tour Strip */}
          {tourStep !== null && (
            <div className="mt-3 flex flex-col gap-2 rounded-md border border-slate-800 bg-slate-900 p-3 text-xs text-slate-100 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="font-mono text-[10px] uppercase tracking-wider text-emerald-400">
                  Guided Tour · Step {tourStep + 1} of {GUIDED_TOUR_STEPS.length}
                </div>
                <div className="font-semibold text-white">{GUIDED_TOUR_STEPS[tourStep].title}</div>
                <div className="text-slate-300">{GUIDED_TOUR_STEPS[tourStep].detail}</div>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                <button
                  type="button"
                  disabled={tourStep === 0}
                  onClick={() => goTour(tourStep - 1)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Back
                </button>
                <button
                  type="button"
                  onClick={() => goTour(tourStep + 1)}
                  className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 font-medium text-white hover:bg-emerald-500"
                >
                  {tourStep === GUIDED_TOUR_STEPS.length - 1 ? 'Finish' : 'Next'} <ChevronRight className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  aria-label="Close guided tour"
                  onClick={() => setTourStep(null)}
                  className="rounded p-1 text-slate-400 hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}
        </header>

        {/* Active Route View */}
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          {view === 'overview' && run && <OverviewView run={run} onNavigate={setView} />}
          {view === 'workspace' && (
            <AuditWorkspaceView
              run={run}
              runsHistory={runsHistory}
              loading={loading}
              error={error}
              onRunDemo={handleRunDemo}
              onResetDemo={handleResetDemo}
              onUploadAudit={handleUploadAudit}
              onSelectRun={handleSelectRun}
              onStartGuidedDemo={startGuidedDemo}
              onNavigate={setView}
            />
          )}
          {view === 'findings' && run && (
            <FindingsWorkbench run={run} onDecision={handleDecision} onInvestigate={handleInvestigate} />
          )}
          {view === 'rulebook' && run && <CompilerView run={run} onRuleDecision={handleRuleDecision} />}
          {view === 'recovery' && run && (
            <DisputesView
              run={run}
              onDispatch={handleDispatch}
              onVendorReply={handleVendorReply}
              onRecordEvent={handleRecordEvent}
            />
          )}
          {view === 'reports' && run && <ReportsView run={run} benchmarks={benchmarks} />}
          {view === 'settings' && <SettingsView health={health} keys={keys} onKeysChange={handleKeysChange} />}
        </main>
      </div>

      {/* Mobile Scrollable Bottom Navigation */}
      <nav
        aria-label="Mobile Navigation"
        className="fixed inset-x-0 bottom-0 z-40 flex overflow-x-auto border-t border-slate-200 bg-white/95 px-1 py-1.5 backdrop-blur-md md:hidden"
      >
        {NAV_ITEMS.map(({ key, label, icon: Icon }) => {
          const active = view === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => setView(key)}
              className={`flex min-w-[68px] flex-1 flex-col items-center gap-0.5 px-1 py-1 text-[10px] font-medium ${
                active ? 'text-slate-900' : 'text-slate-500'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span className="truncate">{label.split(' ')[0]}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}

export default App;
