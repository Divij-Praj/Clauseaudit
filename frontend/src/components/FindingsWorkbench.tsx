import { useMemo, useState } from 'react';
import {
  AlertCircle,
  ArrowUpDown,
  CheckCircle2,
  ExternalLink,
  FileSearch,
  Filter,
  Loader2,
  Search,
  ShieldAlert,
} from 'lucide-react';
import type { AuditFinding, AuditRun } from '../types';
import { formatCount, formatINR } from '../utils/format';

interface Props {
  run: AuditRun;
  onDecision: (findingId: string, decision: string) => Promise<void>;
  onInvestigate: (findingId: string) => Promise<void>;
}

const PAGE_SIZE = 50;

export function FindingsWorkbench({ run, onDecision, onInvestigate }: Props) {
  const [statusFilter, setStatusFilter] = useState<string>('FLAGGED');
  const [sortBy, setSortBy] = useState<'overcharge_desc' | 'date_desc' | 'line_asc'>('overcharge_desc');
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useState<string>(
    () => run.findings.find((f) => f.status !== 'CLEAN')?.finding_id ?? run.findings[0]?.finding_id ?? '',
  );
  const [page, setPage] = useState(0);
  const [busyDecision, setBusyDecision] = useState<string | null>(null);
  const [busyInvestigate, setBusyInvestigate] = useState(false);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = run.findings.filter((f) => {
      if (statusFilter === 'FLAGGED' && (f.status === 'CLEAN' || f.status === 'UNABLE_TO_ESTABLISH')) return false;
      if (statusFilter === 'ABSTAINED' && f.status !== 'UNABLE_TO_ESTABLISH') return false;
      if (statusFilter === 'CLEAN' && f.status !== 'CLEAN') return false;
      if (
        statusFilter !== 'FLAGGED' &&
        statusFilter !== 'ALL' &&
        statusFilter !== 'ABSTAINED' &&
        statusFilter !== 'CLEAN' &&
        f.status !== statusFilter
      ) {
        return false;
      }
      if (!q) return true;
      return (
        f.ref_no.toLowerCase().includes(q) ||
        f.line_id.toLowerCase().includes(q) ||
        f.status_label.toLowerCase().includes(q) ||
        f.clause_id.toLowerCase().includes(q) ||
        JSON.stringify(f.metadata).toLowerCase().includes(q)
      );
    });

    return [...list].sort((a, b) => {
      if (sortBy === 'overcharge_desc') return b.overcharge - a.overcharge || a.line_id.localeCompare(b.line_id);
      if (sortBy === 'date_desc') return b.line_date.localeCompare(a.line_date);
      return a.line_id.localeCompare(b.line_id);
    });
  }, [run.findings, statusFilter, sortBy, search]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages - 1);
  const pageRows = filtered.slice(safePage * PAGE_SIZE, (safePage + 1) * PAGE_SIZE);

  const selected: AuditFinding | undefined =
    run.findings.find((f) => f.finding_id === selectedId) ?? pageRows[0] ?? run.findings[0];

  const handleFilterChange = (val: string) => {
    setStatusFilter(val);
    setPage(0);
    const firstMatch = run.findings.find((f) =>
      val === 'FLAGGED'
        ? f.status !== 'CLEAN' && f.status !== 'UNABLE_TO_ESTABLISH'
        : val === 'ABSTAINED'
        ? f.status === 'UNABLE_TO_ESTABLISH'
        : val === 'CLEAN'
        ? f.status === 'CLEAN'
        : val === 'ALL'
        ? true
        : f.status === val,
    );
    if (firstMatch) setSelectedId(firstMatch.finding_id);
  };

  const handleDecision = async (decision: string) => {
    if (!selected) return;
    setBusyDecision(decision);
    try {
      await onDecision(selected.finding_id, decision);
    } finally {
      setBusyDecision(null);
    }
  };

  const handleInvestigate = async () => {
    if (!selected) return;
    setBusyInvestigate(true);
    try {
      await onInvestigate(selected.finding_id);
    } finally {
      setBusyInvestigate(false);
    }
  };

  const recomAction =
    selected?.investigation?.recommended_action ||
    (selected?.status === 'UNABLE_TO_ESTABLISH'
      ? 'Abstain from Vendor Dispute: Resolve ambiguous rule or missing Sec. 14 dates in Contracts & Rulebook.'
      : selected?.status === 'CLEAN'
      ? 'No recovery action needed; verified compliant against contracted terms.'
      : 'Review calculation trace, confirm partner sign-off, and include line in consolidated Debit Note pack.');

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="flex flex-1 flex-wrap items-center gap-1.5">
            <span className="mr-1 inline-flex items-center gap-1 text-xs font-medium text-slate-500">
              <Filter className="h-3.5 w-3.5" /> Scope:
            </span>
            <button
              type="button"
              onClick={() => handleFilterChange('FLAGGED')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition tabular ${
                statusFilter === 'FLAGGED' ? 'bg-red-700 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              Discrepancies ({formatCount(run.counts.flagged_lines)})
            </button>
            {(run.counts.abstained_lines ?? 0) > 0 && (
              <button
                type="button"
                onClick={() => handleFilterChange('ABSTAINED')}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition tabular ${
                  statusFilter === 'ABSTAINED' ? 'bg-amber-700 text-white' : 'bg-amber-50 text-amber-800 ring-1 ring-amber-200'
                }`}
              >
                Abstained ({run.counts.abstained_lines})
              </button>
            )}
            <button
              type="button"
              onClick={() => handleFilterChange('CLEAN')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition tabular ${
                statusFilter === 'CLEAN' ? 'bg-emerald-700 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              Verified Clean ({formatCount(run.counts.clean_lines)})
            </button>
            <button
              type="button"
              onClick={() => handleFilterChange('ALL')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition tabular ${
                statusFilter === 'ALL' ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              All ({formatCount(run.counts.total_lines)})
            </button>
            {run.breakdown
              .filter((b) => b.status !== 'UNABLE_TO_ESTABLISH')
              .map((b) => (
                <button
                  key={b.status}
                  type="button"
                  onClick={() => handleFilterChange(b.status)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition tabular ${
                    statusFilter === b.status
                      ? 'bg-slate-800 text-white'
                      : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {b.label} ({b.count}) · {formatINR(b.overcharge, true)}
                </button>
              ))}
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <div className="flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs">
              <ArrowUpDown className="h-3.5 w-3.5 text-slate-500" />
              <select
                aria-label="Sort findings"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
                className="bg-transparent text-xs font-medium text-slate-700 focus:outline-none"
              >
                <option value="overcharge_desc">Highest Overcharge</option>
                <option value="date_desc">Latest Date</option>
                <option value="line_asc">Line ID Order</option>
              </select>
            </div>
            <div className="relative w-full sm:w-56">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(0);
                }}
                placeholder="Search AWB, Invoice, SKU..."
                className="w-full rounded-md border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-2.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:bg-white focus:outline-none"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Table + Evidence Explorer Pane */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="flex flex-col overflow-hidden rounded-lg border border-slate-200 bg-white lg:col-span-7">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-3.5 py-2.5 font-medium">Reference / Date</th>
                  <th className="px-3 py-2.5 font-medium">Determination & Clause</th>
                  <th className="px-3 py-2.5 text-right font-medium">Actual</th>
                  <th className="px-3 py-2.5 text-right font-medium">Expected</th>
                  <th className="px-3.5 py-2.5 text-right font-medium">Discrepancy</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pageRows.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center text-sm text-slate-500">
                      No invoice lines match the current filter.
                    </td>
                  </tr>
                ) : (
                  pageRows.map((row) => {
                    const isSel = selected?.finding_id === row.finding_id;
                    const isClean = row.status === 'CLEAN';
                    const isAbstain = row.status === 'UNABLE_TO_ESTABLISH';
                    return (
                      <tr
                        key={row.finding_id}
                        onClick={() => setSelectedId(row.finding_id)}
                        className={`cursor-pointer transition ${isSel ? 'bg-slate-100/90' : 'hover:bg-slate-50'}`}
                      >
                        <td className="px-3.5 py-2.5">
                          <div className="font-mono font-medium text-slate-900">{row.ref_no}</div>
                          <div className="text-[11px] text-slate-500">{row.line_date || 'No date'}</div>
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`inline-flex rounded px-2 py-0.5 text-[11px] font-medium ${
                                isClean
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : isAbstain
                                  ? 'bg-amber-50 text-amber-800'
                                  : 'bg-red-50 text-red-700'
                              }`}
                            >
                              {row.status_label}
                            </span>
                            {row.human_decision && (
                              <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-white">
                                {row.human_decision.replace('_DISPUTE', '')}
                              </span>
                            )}
                          </div>
                          {!isClean && (
                            <div className="mt-0.5 font-mono text-[10px] text-slate-500">
                              {row.clause_id} (p.{row.clause_page}) · Conf {Math.round((row.confidence ?? 0.99) * 100)}%
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular text-slate-700">
                          {formatINR(row.billed_total)}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular text-slate-500">
                          {formatINR(row.expected_total)}
                        </td>
                        <td
                          className={`px-3.5 py-2.5 text-right font-mono font-semibold tabular ${
                            row.overcharge > 0 ? 'text-red-700' : 'text-slate-500'
                          }`}
                        >
                          {row.overcharge > 0 ? `+${formatINR(row.overcharge)}` : '₹0.00'}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          <div className="mt-auto flex items-center justify-between border-t border-slate-200 bg-slate-50 px-3.5 py-2 text-xs text-slate-600 tabular">
            <span>
              Showing {filtered.length === 0 ? 0 : safePage * PAGE_SIZE + 1}–
              {Math.min((safePage + 1) * PAGE_SIZE, filtered.length)} of {formatCount(filtered.length)}
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={safePage === 0}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 disabled:opacity-40"
              >
                Prev
              </button>
              <span className="px-1 font-mono">
                {safePage + 1}/{totalPages}
              </span>
              <button
                type="button"
                disabled={safePage >= totalPages - 1}
                onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </div>

        {/* Forensic Evidence Pane */}
        <div className="lg:col-span-5">
          {selected ? (
            <div className="sticky top-4 space-y-4 rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="font-mono text-[11px] text-slate-500">
                    {run.contract.vendor_name} · {selected.line_id} · {selected.line_date}
                  </div>
                  <h3 className="mt-0.5 font-mono text-lg font-semibold text-slate-900">{selected.ref_no}</h3>
                </div>
                <span
                  className={`rounded px-2.5 py-1 text-xs font-medium ${
                    selected.status === 'CLEAN'
                      ? 'bg-emerald-50 text-emerald-700'
                      : selected.status === 'UNABLE_TO_ESTABLISH'
                      ? 'bg-amber-50 text-amber-800'
                      : 'bg-red-50 text-red-700'
                  }`}
                >
                  {selected.status_label}
                </span>
              </div>

              <div className="grid grid-cols-3 gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-center tabular">
                <div>
                  <div className="text-[11px] text-slate-500">Actual Charge</div>
                  <div className="font-mono text-sm font-semibold text-slate-900">{formatINR(selected.billed_total)}</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-500">Contract Expected</div>
                  <div className="font-mono text-sm font-semibold text-emerald-700">{formatINR(selected.expected_total)}</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-500">Discrepancy</div>
                  <div className={`font-mono text-sm font-semibold ${selected.overcharge > 0 ? 'text-red-700' : 'text-slate-600'}`}>
                    {formatINR(selected.overcharge)}
                  </div>
                </div>
              </div>

              {selected.overcharge > 0 && (
                <div className="flex items-center justify-between rounded border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] tabular">
                  <span className="text-slate-600">
                    Commercial Error: <strong className="font-mono text-slate-900">{formatINR(selected.commercial_overcharge ?? selected.overcharge)}</strong>
                  </span>
                  <span className="text-slate-600">
                    Statutory Tax Error: <strong className="font-mono text-slate-900">{formatINR(selected.tax_overcharge ?? 0)}</strong>
                  </span>
                </div>
              )}

              <div>
                <div className="mb-1 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <span>Calculation Trace</span>
                  <span className="font-mono">Conf {Math.round((selected.confidence ?? 0.99) * 100)}%</span>
                </div>
                <p className="rounded border border-slate-200 bg-slate-50 p-3 font-mono text-xs leading-relaxed text-slate-800">
                  {selected.math_proof}
                </p>
              </div>

              {selected.clause_id && (
                <div>
                  <div className="mb-1 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <span>Governing Contract Clause</span>
                    <span className="font-mono">
                      {selected.clause_id} · Page {selected.clause_page}
                    </span>
                  </div>
                  <blockquote className="rounded border-l-2 border-slate-800 bg-slate-50 p-3 text-xs italic text-slate-700">
                    "{selected.clause_quote}"
                  </blockquote>
                </div>
              )}

              {selected.needs_human_review && (
                <div className="flex items-start gap-2 rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <div className="font-semibold">Human Review Flagged</div>
                    <div>{selected.review_reason || 'Ambiguity or materiality review required.'}</div>
                  </div>
                </div>
              )}

              <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                <span className="font-semibold text-slate-900">Recommended Action: </span>
                {recomAction}
              </div>

              {selected.status !== 'CLEAN' && selected.status !== 'UNABLE_TO_ESTABLISH' && (
                <div className="space-y-2 border-t border-slate-200 pt-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-600">Review Decision</span>
                    {selected.human_decision && (
                      <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" /> {selected.human_decision}
                      </span>
                    )}
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <button
                      type="button"
                      disabled={busyDecision !== null}
                      onClick={() => handleDecision('APPROVED_DISPUTE')}
                      className={`rounded-md px-2.5 py-2 text-xs font-medium transition ${
                        selected.human_decision === 'APPROVED_DISPUTE'
                          ? 'bg-emerald-700 text-white'
                          : 'border border-emerald-700 text-emerald-800 hover:bg-emerald-50'
                      }`}
                    >
                      Approve Dispute
                    </button>
                    <button
                      type="button"
                      disabled={busyDecision !== null}
                      onClick={() => handleDecision('ESCALATED')}
                      className={`rounded-md px-2.5 py-2 text-xs font-medium transition ${
                        selected.human_decision === 'ESCALATED'
                          ? 'bg-red-700 text-white'
                          : 'border border-red-300 text-red-700 hover:bg-red-50'
                      }`}
                    >
                      Escalate
                    </button>
                    <button
                      type="button"
                      disabled={busyDecision !== null}
                      onClick={() => handleDecision('WAIVED')}
                      className={`rounded-md px-2.5 py-2 text-xs font-medium transition ${
                        selected.human_decision === 'WAIVED'
                          ? 'bg-slate-700 text-white'
                          : 'border border-slate-300 text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      Waive
                    </button>
                  </div>
                </div>
              )}

              {/* Provenance Verification */}
              <div className="space-y-2.5 border-t border-slate-200 pt-3">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                    <FileSearch className="h-3.5 w-3.5 text-slate-600" />
                    Dated Statutory & External Reference Evidence
                  </span>
                  <button
                    type="button"
                    disabled={busyInvestigate}
                    onClick={handleInvestigate}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    {busyInvestigate && <Loader2 className="h-3 w-3 animate-spin" />}
                    {selected.investigation ? 'Re-Verify Evidence' : 'Verify Evidence'}
                  </button>
                </div>

                {selected.investigation ? (
                  <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[10px] font-semibold text-white">
                        {selected.investigation.dispute_strength}
                      </span>
                      <span className="font-mono text-[10px] text-slate-500">{selected.investigation.mode}</span>
                    </div>
                    {selected.investigation.citations.map((cit, idx) => (
                      <a
                        key={idx}
                        href={cit.url}
                        target="_blank"
                        rel="noreferrer"
                        className="block rounded border border-slate-200 bg-white p-2.5 transition hover:border-slate-400"
                      >
                        <div className="flex items-center justify-between gap-2 font-medium text-slate-900">
                          <span className="truncate">{cit.title}</span>
                          <ExternalLink className="h-3 w-3 shrink-0 text-slate-400" />
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1.5 font-mono text-[10px] text-slate-500">
                          {cit.doc_id && <span className="rounded bg-slate-100 px-1">{cit.doc_id}</span>}
                          {cit.source_tier && <span className="rounded bg-emerald-50 px-1 text-emerald-800">{cit.source_tier}</span>}
                          {cit.effective_from && <span>eff. {cit.effective_from}</span>}
                        </div>
                        <div className="mt-1 text-[11px] text-slate-600">{cit.snippet}</div>
                        {cit.authoritative_note && (
                          <div className="mt-1 text-[10px] italic text-amber-800">{cit.authoritative_note}</div>
                        )}
                      </a>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">
                    Click "Verify Evidence" to attach dated CBIC circular, Time-of-Supply, or non-binding postal discovery provenance.
                  </p>
                )}
              </div>
            </div>
          ) : (
            <div className="flex h-48 items-center justify-center rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
              <AlertCircle className="mr-2 h-4 w-4" /> Select any billing line to inspect its evidence trace.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
