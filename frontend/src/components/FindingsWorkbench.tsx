import { useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  FileSearch,
  Filter,
  Loader2,
  Search,
  ShieldAlert,
  Sparkles,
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
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useState<string>(
    () => run.findings.find((f) => f.status !== 'CLEAN')?.finding_id ?? run.findings[0]?.finding_id ?? '',
  );
  const [page, setPage] = useState(0);
  const [busyDecision, setBusyDecision] = useState<string | null>(null);
  const [busyInvestigate, setBusyInvestigate] = useState(false);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return run.findings.filter((f) => {
      if (statusFilter === 'FLAGGED' && (f.status === 'CLEAN' || f.status === 'UNABLE_TO_ESTABLISH')) return false;
      if (statusFilter === 'ABSTAINED' && f.status !== 'UNABLE_TO_ESTABLISH') return false;
      if (statusFilter !== 'FLAGGED' && statusFilter !== 'ALL' && statusFilter !== 'ABSTAINED' && f.status !== statusFilter) return false;
      if (!q) return true;
      return (
        f.ref_no.toLowerCase().includes(q) ||
        f.line_id.toLowerCase().includes(q) ||
        f.status_label.toLowerCase().includes(q) ||
        f.clause_id.toLowerCase().includes(q) ||
        JSON.stringify(f.metadata).toLowerCase().includes(q)
      );
    });
  }, [run.findings, statusFilter, search]);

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

  return (
    <div className="space-y-4">
      {/* Category Pills & Search Toolbar */}
      <div className="rounded-xl border border-[#E3DDD1] bg-white p-4 shadow-xs">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="flex flex-1 flex-wrap items-center gap-1.5">
            <span className="mr-1 inline-flex items-center gap-1 text-xs font-medium text-[#5A6560]">
              <Filter className="h-3.5 w-3.5" /> Filter:
            </span>
            <button
              type="button"
              onClick={() => handleFilterChange('FLAGGED')}
              className={`rounded-full px-3 py-1 text-xs font-medium transition tabular ${
                statusFilter === 'FLAGGED'
                  ? 'bg-[#B4532A] text-white'
                  : 'bg-[#F3EFE6] text-[#38453F] hover:bg-[#E7E1D3]'
              }`}
            >
              Overcharges ({formatCount(run.counts.flagged_lines)})
            </button>
            {(run.counts.abstained_lines ?? 0) > 0 && (
              <button
                type="button"
                onClick={() => handleFilterChange('ABSTAINED')}
                className={`rounded-full px-3 py-1 text-xs font-medium transition tabular ${
                  statusFilter === 'ABSTAINED'
                    ? 'bg-[#9A5B13] text-white'
                    : 'bg-[#FEF3E6] text-[#9A5B13] ring-1 ring-[#EED2A5]'
                }`}
              >
                Abstained / Ambiguous ({run.counts.abstained_lines})
              </button>
            )}
            <button
              type="button"
              onClick={() => handleFilterChange('ALL')}
              className={`rounded-full px-3 py-1 text-xs font-medium transition tabular ${
                statusFilter === 'ALL'
                  ? 'bg-[#14231F] text-white'
                  : 'bg-[#F3EFE6] text-[#38453F] hover:bg-[#E7E1D3]'
              }`}
            >
              All Lines ({formatCount(run.counts.total_lines)})
            </button>
            {run.breakdown
              .filter((b) => b.status !== 'UNABLE_TO_ESTABLISH')
              .map((b) => (
                <button
                  key={b.status}
                  type="button"
                  onClick={() => handleFilterChange(b.status)}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition tabular ${
                    statusFilter === b.status
                      ? 'bg-[#1F4D3F] text-white'
                      : 'bg-[#FAF8F4] text-[#38453F] ring-1 ring-[#E3DDD1] hover:bg-[#EFEBE2]'
                  }`}
                >
                  {b.label} ({b.count}) · {formatINR(b.overcharge, true)}
                </button>
              ))}
          </div>

          <div className="relative w-full shrink-0 lg:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#5A6560]" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
              placeholder="Search AWB, Invoice, SKU..."
              className="w-full rounded-lg border border-[#DDD6C8] bg-[#FAF8F4] py-1.5 pl-8 pr-3 text-xs text-[#14231F] placeholder:text-[#7B8580] focus:border-[#1F4D3F] focus:bg-white focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Main Split: Line Table + Forensic Proof Panel */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="flex flex-col overflow-hidden rounded-xl border border-[#E3DDD1] bg-white shadow-xs lg:col-span-7">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E3DDD1] bg-[#FAF8F4] text-[11px] uppercase tracking-wider text-[#5A6560]">
                <tr>
                  <th className="px-3.5 py-2.5 font-medium">Ref / Date</th>
                  <th className="px-3 py-2.5 font-medium">Audit Finding</th>
                  <th className="px-3 py-2.5 text-right font-medium">Billed</th>
                  <th className="px-3 py-2.5 text-right font-medium">Expected</th>
                  <th className="px-3.5 py-2.5 text-right font-medium">Overcharge</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F0ECE3]">
                {pageRows.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center text-sm text-[#5A6560]">
                      No billing lines match this filter.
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
                        className={`cursor-pointer transition ${isSel ? 'bg-[#EEF4F0]' : 'hover:bg-[#FAF8F4]'}`}
                      >
                        <td className="px-3.5 py-2.5">
                          <div className="font-mono font-medium text-[#14231F]">{row.ref_no}</div>
                          <div className="text-[11px] text-[#5A6560]">{row.line_date}</div>
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                                isClean
                                  ? 'bg-[#EAF3EC] text-[#1F4D3F]'
                                  : isAbstain || row.needs_human_review
                                  ? 'bg-[#FEF3E6] text-[#9A5B13]'
                                  : 'bg-[#FBECE6] text-[#B4532A]'
                              }`}
                            >
                              {row.status_label}
                            </span>
                            {row.human_decision && (
                              <span className="rounded bg-[#14231F] px-1.5 py-0.5 font-mono text-[10px] text-white">
                                {row.human_decision.replace('_DISPUTE', '')}
                              </span>
                            )}
                          </div>
                          {!isClean && (
                            <div className="mt-0.5 font-mono text-[10px] text-[#5A6560]">
                              {row.clause_id} (p.{row.clause_page}) · Conf {Math.round((row.confidence ?? 0.99) * 100)}%
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular text-[#38453F]">
                          {formatINR(row.billed_total)}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular text-[#5A6560]">
                          {formatINR(row.expected_total)}
                        </td>
                        <td
                          className={`px-3.5 py-2.5 text-right font-mono font-semibold tabular ${
                            row.overcharge > 0 ? 'text-[#B4532A]' : 'text-[#1F4D3F]'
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

          <div className="mt-auto flex items-center justify-between border-t border-[#E3DDD1] bg-[#FAF8F4] px-3.5 py-2 text-xs text-[#5A6560] tabular">
            <span>
              Showing {filtered.length === 0 ? 0 : safePage * PAGE_SIZE + 1}–
              {Math.min((safePage + 1) * PAGE_SIZE, filtered.length)} of {formatCount(filtered.length)} lines
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={safePage === 0}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
                className="rounded border border-[#DDD6C8] bg-white px-2.5 py-1 font-medium text-[#14231F] disabled:opacity-40"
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
                className="rounded border border-[#DDD6C8] bg-white px-2.5 py-1 font-medium text-[#14231F] disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </div>

        {/* Forensic Proof Inspector */}
        <div className="lg:col-span-5">
          {selected ? (
            <div className="sticky top-4 space-y-4 rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="font-mono text-xs text-[#5A6560]">
                    Line {selected.line_id} · {selected.line_date} · Conf {Math.round((selected.confidence ?? 0.99) * 100)}%
                  </div>
                  <h3 className="mt-0.5 font-mono text-lg font-semibold text-[#14231F]">
                    {selected.ref_no}
                  </h3>
                </div>
                <span
                  className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                    selected.status === 'CLEAN'
                      ? 'bg-[#EAF3EC] text-[#1F4D3F]'
                      : selected.status === 'UNABLE_TO_ESTABLISH'
                      ? 'bg-[#FEF3E6] text-[#9A5B13]'
                      : 'bg-[#FBECE6] text-[#B4532A]'
                  }`}
                >
                  {selected.status_label}
                </span>
              </div>

              {/* Three-way Rupee Decomposition */}
              <div className="grid grid-cols-3 gap-2 rounded-lg bg-[#FAF8F4] p-3 text-center tabular">
                <div>
                  <div className="text-[11px] text-[#5A6560]">Vendor Billed</div>
                  <div className="font-mono text-sm font-semibold text-[#14231F]">
                    {formatINR(selected.billed_total)}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#5A6560]">Contract Due</div>
                  <div className="font-mono text-sm font-semibold text-[#1F4D3F]">
                    {formatINR(selected.expected_total)}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#5A6560]">Recoverable</div>
                  <div
                    className={`font-mono text-sm font-semibold ${
                      selected.overcharge > 0 ? 'text-[#B4532A]' : 'text-[#1F4D3F]'
                    }`}
                  >
                    {formatINR(selected.overcharge)}
                  </div>
                </div>
              </div>

              {/* Commercial vs Statutory Tax Separation */}
              {selected.overcharge > 0 && (
                <div className="flex items-center justify-between rounded-lg border border-[#EAE4D8] bg-[#FAF8F4] px-3 py-2 text-[11px] tabular">
                  <span className="text-[#5A6560]">
                    Commercial Rate Error:{' '}
                    <strong className="font-mono text-[#14231F]">
                      {formatINR(selected.commercial_overcharge ?? selected.overcharge)}
                    </strong>
                  </span>
                  <span className="text-[#5A6560]">
                    Statutory Tax Mismatch:{' '}
                    <strong className="font-mono text-[#14231F]">
                      {formatINR(selected.tax_overcharge ?? 0)}
                    </strong>
                  </span>
                </div>
              )}

              <div>
                <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[#5A6560]">
                  Deterministic Arithmetic Proof
                </div>
                <p className="rounded-lg border border-[#E8E2D6] bg-[#FDFCF9] p-3 font-mono text-xs leading-relaxed text-[#14231F]">
                  {selected.math_proof}
                </p>
              </div>

              {selected.clause_id && (
                <div>
                  <div className="mb-1 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#5A6560]">
                    <span>Contract Clause Authority</span>
                    <span className="font-mono">
                      {selected.clause_id} · Page {selected.clause_page}
                    </span>
                  </div>
                  <blockquote className="rounded-lg border-l-2 border-[#1F4D3F] bg-[#F7FAF8] p-3 text-xs italic text-[#2B3A33]">
                    "{selected.clause_quote}"
                  </blockquote>
                </div>
              )}

              {selected.needs_human_review && (
                <div className="flex items-start gap-2 rounded-lg border border-[#EED2A5] bg-[#FEF8ED] p-3 text-xs text-[#804B0E]">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <div className="font-semibold">Partner Sign-Off Required</div>
                    <div>{selected.review_reason || 'Ambiguity or high-value exception triggered.'}</div>
                  </div>
                </div>
              )}

              {selected.status !== 'CLEAN' && selected.status !== 'UNABLE_TO_ESTABLISH' && (
                <div className="space-y-2 border-t border-[#EEE9DE] pt-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-[#5A6560]">Audit Partner Decision</span>
                    {selected.human_decision && (
                      <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-[#1F4D3F]">
                        <CheckCircle2 className="h-3.5 w-3.5" /> {selected.human_decision}
                      </span>
                    )}
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <button
                      type="button"
                      disabled={busyDecision !== null}
                      onClick={() => handleDecision('APPROVED_DISPUTE')}
                      className={`rounded-lg px-2.5 py-2 text-xs font-medium transition ${
                        selected.human_decision === 'APPROVED_DISPUTE'
                          ? 'bg-[#1F4D3F] text-white'
                          : 'border border-[#1F4D3F] text-[#1F4D3F] hover:bg-[#F1F6F2]'
                      }`}
                    >
                      Approve Dispute
                    </button>
                    <button
                      type="button"
                      disabled={busyDecision !== null}
                      onClick={() => handleDecision('ESCALATED')}
                      className={`rounded-lg px-2.5 py-2 text-xs font-medium transition ${
                        selected.human_decision === 'ESCALATED'
                          ? 'bg-[#B4532A] text-white'
                          : 'border border-[#B4532A] text-[#B4532A] hover:bg-[#FDF4F0]'
                      }`}
                    >
                      Escalate
                    </button>
                    <button
                      type="button"
                      disabled={busyDecision !== null}
                      onClick={() => handleDecision('WAIVED')}
                      className={`rounded-lg px-2.5 py-2 text-xs font-medium transition ${
                        selected.human_decision === 'WAIVED'
                          ? 'bg-[#5A6560] text-white'
                          : 'border border-[#D5CEC0] text-[#5A6560] hover:bg-[#FAF8F4]'
                      }`}
                    >
                      Waive
                    </button>
                  </div>
                </div>
              )}

              {/* Statutory Verification w/ Provenance */}
              <div className="space-y-2.5 border-t border-[#EEE9DE] pt-3">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#14231F]">
                    <FileSearch className="h-3.5 w-3.5 text-[#1F4D3F]" />
                    Dated Statutory & Evidence Provenance
                  </span>
                  <button
                    type="button"
                    disabled={busyInvestigate}
                    onClick={handleInvestigate}
                    className="inline-flex items-center gap-1 rounded-md border border-[#D5CEC0] bg-[#FAF8F4] px-2.5 py-1 text-[11px] font-medium text-[#14231F] transition hover:bg-[#EFEBE2] disabled:opacity-50"
                  >
                    {busyInvestigate ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <Sparkles className="h-3 w-3 text-[#1F4D3F]" />
                    )}
                    {selected.investigation ? 'Re-Verify (Olostep/CBIC)' : 'Verify Rule'}
                  </button>
                </div>

                {selected.investigation ? (
                  <div className="space-y-2.5 rounded-lg border border-[#E3DDD1] bg-[#FAF8F4] p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="rounded bg-[#1F4D3F] px-2 py-0.5 font-mono text-[10px] font-semibold text-white">
                        {selected.investigation.dispute_strength}
                      </span>
                      <span className="font-mono text-[10px] text-[#5A6560]">
                        {selected.investigation.mode}
                      </span>
                    </div>
                    <p className="leading-relaxed text-[#2B3A33]">{selected.investigation.summary}</p>
                    {selected.investigation.citations.length > 0 && (
                      <div className="space-y-1.5 pt-1">
                        {selected.investigation.citations.map((cit, idx) => (
                          <a
                            key={idx}
                            href={cit.url}
                            target="_blank"
                            rel="noreferrer"
                            className="block rounded border border-[#E3DDD1] bg-white p-2 transition hover:border-[#1F4D3F]"
                          >
                            <div className="flex items-center justify-between gap-2 font-medium text-[#1F4D3F]">
                              <span className="truncate">{cit.title}</span>
                              <ExternalLink className="h-3 w-3 shrink-0" />
                            </div>
                            <div className="mt-1 flex flex-wrap gap-1.5 font-mono text-[10px] text-[#5A6560]">
                              {cit.doc_id && <span className="rounded bg-[#EFEBE2] px-1">{cit.doc_id}</span>}
                              {cit.source_tier && <span className="rounded bg-[#EAF3EC] px-1 text-[#1F4D3F]">{cit.source_tier}</span>}
                              {cit.effective_from && <span>eff. {cit.effective_from}</span>}
                            </div>
                            <div className="mt-1 line-clamp-2 text-[11px] text-[#5A6560]">{cit.snippet}</div>
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-[#7B8580]">
                    Click "Verify Rule" to check dated CBIC Time-of-Supply circulars (including 2025-09-22 GTA changes), India Post metro codes, or PPAC fuel index.
                  </p>
                )}
              </div>
            </div>
          ) : (
            <div className="flex h-48 items-center justify-center rounded-xl border border-[#E3DDD1] bg-white p-6 text-sm text-[#5A6560]">
              <AlertCircle className="mr-2 h-4 w-4" /> Select any billing line to inspect its contract proof.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
