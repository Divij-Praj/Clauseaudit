import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  History,
  Loader2,
  Mail,
  MessageSquare,
  Send,
  Webhook,
} from 'lucide-react';
import { api } from '../api';
import type { AuditRun } from '../types';
import { formatCount, formatINR } from '../utils/format';

interface Props {
  run: AuditRun;
  onDispatch: (channel: string, webhookUrl: string) => Promise<void>;
  onVendorReply: (text: string) => Promise<void>;
  onRecordEvent: (params: {
    event_type: string;
    amount: number;
    reference_no: string;
    note: string;
  }) => Promise<void>;
}

const ALL_STAGES = [
  { key: 'CLAIM_DETECTED', label: 'Detected' },
  { key: 'CLAIM_VALIDATED', label: 'Validated' },
  { key: 'SUBMITTED', label: 'Submitted' },
  { key: 'VENDOR_ACKNOWLEDGED', label: 'Acknowledged' },
  { key: 'VENDOR_ACCEPTED', label: 'Accepted' },
  { key: 'CN_ISSUED', label: 'CN Issued' },
  { key: 'CN_UTILIZED', label: 'CN Utilized' },
  { key: 'CASH_REFUND_RECEIVED', label: 'Cash Received' },
  { key: 'BENEFIT_RECONCILED', label: 'Reconciled' },
  { key: 'FEE_INVOICED', label: 'Fee Invoiced' },
  { key: 'FEE_PAID', label: 'Fee Paid' },
];

export function DisputesView({ run, onDispatch, onVendorReply, onRecordEvent }: Props) {
  const dp = run.dispute_pack;
  const [lang, setLang] = useState<'en' | 'hi'>('en');
  const [copied, setCopied] = useState(false);
  const [webhookUrl, setWebhookUrl] = useState('');
  const [busyDispatch, setBusyDispatch] = useState(false);
  const [replyText, setReplyText] = useState('');
  const [busyReply, setBusyReply] = useState(false);

  // Append-only Recovery Event Form (NO fabricated default reference or full-claim auto-fill!)
  const [eventType, setEventType] = useState<string>('CN_ISSUED');
  const [eventRef, setEventRef] = useState<string>('');
  const [eventAmount, setEventAmount] = useState<string>('');
  const [eventNote, setEventNote] = useState<string>('');
  const [eventError, setEventError] = useState<string | null>(null);
  const [busyEvent, setBusyEvent] = useState(false);

  useEffect(() => {
    setEventError(null);
    setEventRef('');
    setEventAmount('');
    setEventNote('');
    setReplyText('');
  }, [run.run_id]);

  if (!dp) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
        Zero claimable discrepancies detected in this audit run — no Debit Note schedule generated.
      </div>
    );
  }

  const stage = run.economics.recovery_stage || dp.recovery_stage || 'CLAIM_VALIDATED';
  const stageIdx = Math.max(0, ALL_STAGES.findIndex((s) => s.key === stage));
  const activeDraft = lang === 'en' ? dp.email_body : dp.whatsapp_hi;

  const copyDraft = async () => {
    try {
      await navigator.clipboard.writeText(activeDraft);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* ignore */
    }
  };

  const handleDispatch = async (channel: string) => {
    setBusyDispatch(true);
    try {
      await onDispatch(channel, webhookUrl);
    } finally {
      setBusyDispatch(false);
    }
  };

  const handleSubmitReply = async () => {
    if (!replyText.trim()) return;
    setBusyReply(true);
    try {
      await onVendorReply(replyText.trim());
    } finally {
      setBusyReply(false);
    }
  };

  const handleRecordEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setEventError(null);
    const amt = Number(eventAmount);
    if (!eventRef.trim() || eventRef.trim().length < 4) {
      setEventError('Enter an authentic external CN / UTR / Settlement reference (4–48 chars).');
      return;
    }
    if (!Number.isFinite(amt) || amt <= 0) {
      setEventError('Enter a verified positive INR amount (> 0).');
      return;
    }
    setBusyEvent(true);
    try {
      await onRecordEvent({
        event_type: eventType,
        amount: amt,
        reference_no: eventRef.trim(),
        note: eventNote.trim(),
      });
      setEventRef('');
      setEventAmount('');
      setEventNote('');
    } catch (err) {
      setEventError(err instanceof Error ? err.message : 'Ledger update rejected.');
    } finally {
      setBusyEvent(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* 12-Stage FinOps Recovery Ledger Summary */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <span className="font-mono font-semibold text-slate-900">{dp.dispute_id}</span>
              <span>·</span>
              <span>{dp.vendor_name}</span>
              <span>·</span>
              <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700">
                {dp.dispatch_status}
              </span>
            </div>
            <h1 className="mt-1 font-serif text-2xl font-normal text-slate-900">
              Disputes & 12-Stage Recovery Ledger ({formatCount(dp.flagged_lines)} Claimed Lines)
            </h1>
          </div>

          <a
            href={api.exportUrl(run.run_id)}
            className="inline-flex items-center justify-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            <Download className="h-4 w-4" /> Export Evidence Excel (.xlsx)
          </a>
        </div>

        {/* 12-Stage Bar */}
        <div className="mt-4 flex flex-wrap items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 p-3 text-[11px]">
          {ALL_STAGES.map((st, idx) => {
            const done = stage !== 'REVERSED' && stageIdx >= idx;
            return (
              <span
                key={st.key}
                className={`rounded px-2 py-0.5 font-mono font-medium ${
                  done ? 'bg-emerald-700 text-white' : 'border border-slate-200 bg-white text-slate-500'
                }`}
              >
                {idx + 1}. {st.label}
              </span>
            );
          })}
          <span
            className={`rounded px-2 py-0.5 font-mono font-medium ${
              stage === 'REVERSED' ? 'bg-red-700 text-white' : 'border border-slate-200 bg-white text-slate-500'
            }`}
          >
            12. Reversed
          </span>
        </div>

        {/* Exact Balance Grid (Strictly Separating Claim -> Accepted -> CN Issued -> Utilized/Refund -> Fee) */}
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8 tabular">
          <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] uppercase text-slate-500">Claimed</div>
            <div className="mt-0.5 font-mono text-sm font-semibold text-slate-900">{formatINR(dp.total_overcharge)}</div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] uppercase text-slate-500">Accepted</div>
            <div className="mt-0.5 font-mono text-sm font-semibold text-slate-900">{formatINR(dp.accepted_amount)}</div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] uppercase text-slate-500">CN Issued</div>
            <div className="mt-0.5 font-mono text-sm font-semibold text-slate-900">{formatINR(dp.cn_issued_amount)}</div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] uppercase text-slate-500">CN Utilized</div>
            <div className="mt-0.5 font-mono text-sm font-semibold text-emerald-700">{formatINR(dp.cn_utilized_amount)}</div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] uppercase text-slate-500">Cash Refund</div>
            <div className="mt-0.5 font-mono text-sm font-semibold text-emerald-700">{formatINR(dp.cash_refund_amount)}</div>
          </div>
          <div className="rounded border border-emerald-200 bg-emerald-50 p-2.5">
            <div className="text-[10px] uppercase text-emerald-800">Realized Total</div>
            <div className="mt-0.5 font-mono text-sm font-semibold text-emerald-800">{formatINR(dp.realized_benefit_amount)}</div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] uppercase text-slate-500">Outstanding</div>
            <div className="mt-0.5 font-mono text-sm font-semibold text-red-700">{formatINR(dp.outstanding_balance)}</div>
          </div>
          <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] uppercase text-slate-500">Fee Earned / Paid</div>
            <div className="mt-0.5 font-mono text-xs font-semibold text-slate-900">
              {formatINR(dp.firm_contingency_earned)} / {formatINR(dp.fee_paid_amount)}
            </div>
          </div>
        </div>
      </div>

      {/* Main Operations Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Append-Only Ledger Event Recorder + Timeline + Reply Classifier */}
        <div className="space-y-5 lg:col-span-6">
          {/* Verified Settlement / Partial CN / Reversal Form */}
          <form onSubmit={handleRecordEvent} className="rounded-lg border border-slate-200 bg-white p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Record Verified Ledger Event</h2>
              <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[10px] text-slate-600">
                Fee Basis: {dp.fee_rate_pct ?? 20}% on Realized Benefit
              </span>
            </div>
            <p className="text-xs text-slate-600">
              Supports partial Credit Notes, multiple settlement tranches, balance cap checks, duplicate-ref idempotency, and reversals.
            </p>

            {eventError && (
              <div className="flex items-start gap-2 rounded border border-red-200 bg-red-50 p-2.5 text-xs text-red-700">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{eventError}</span>
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="block text-xs">
                <span className="text-slate-600">Event Type</span>
                <select
                  value={eventType}
                  onChange={(e) => setEventType(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                >
                  <option value="CN_ISSUED">Credit Note Issued (Document Only)</option>
                  <option value="CN_UTILIZED">Credit Note Utilized / Adjusted</option>
                  <option value="CASH_REFUND_RECEIVED">Cash / NEFT Refund Received</option>
                  <option value="BENEFIT_RECONCILED">Benefit Reconciled on Settlement</option>
                  <option value="FEE_INVOICED">ClauseAudit Fee Invoiced</option>
                  <option value="FEE_PAID">ClauseAudit Fee Paid</option>
                  <option value="REVERSED">Reversal / Supplier Counter-Dispute</option>
                </select>
              </label>
              <label className="block text-xs">
                <span className="text-slate-600">Verified Reference No *</span>
                <input
                  type="text"
                  value={eventRef}
                  onChange={(e) => setEventRef(e.target.value)}
                  placeholder="e.g. CN-2026-441 or UTR-882190"
                  className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
                />
              </label>
              <label className="block text-xs">
                <span className="text-slate-600">Amount (INR) *</span>
                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  value={eventAmount}
                  onChange={(e) => setEventAmount(e.target.value)}
                  placeholder="Enter exact amount (partial allowed)"
                  className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
                />
              </label>
              <label className="block text-xs">
                <span className="text-slate-600">Audit Note</span>
                <input
                  type="text"
                  value={eventNote}
                  onChange={(e) => setEventNote(e.target.value)}
                  placeholder="Invoice adjusted / TDS / note"
                  className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </label>
            </div>

            <button
              type="submit"
              disabled={busyEvent}
              className="inline-flex items-center gap-1.5 rounded-md bg-emerald-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
            >
              {busyEvent && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Append Ledger Event
            </button>
          </form>

          {/* Append-Only Event History */}
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <History className="h-4 w-4 text-slate-600" /> Append-Only Recovery Event Log
            </div>
            {dp.events.length === 0 ? (
              <p className="text-xs text-slate-500">No settlement or Credit Note events posted yet.</p>
            ) : (
              <div className="space-y-2">
                {dp.events.map((ev) => (
                  <div
                    key={ev.event_id}
                    className="flex items-center justify-between rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-mono font-semibold text-slate-900">{ev.event_type}</span>{' '}
                      <span className="font-mono text-slate-600">({ev.reference_no})</span>
                      {ev.note && <div className="text-[11px] text-slate-500">{ev.note}</div>}
                    </div>
                    <div className="text-right font-mono tabular font-semibold text-slate-900">
                      {ev.event_type === 'REVERSED' ? `-${formatINR(ev.amount)}` : formatINR(ev.amount)}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Inbound Vendor Reply Webhook Tester (Explicitly Labeled Simulator in Demo Mode) */}
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">Inbound Vendor Reply Classifier</h3>
              {run.is_demo && (
                <span className="rounded bg-amber-100 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-800">
                  SIMULATED INBOX TESTER
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-600">
              Unknown or unclear replies stay <code className="font-mono">UNCLEAR</code>; missing amounts stay ₹0.00 (never auto-defaulted).
            </p>
            {run.is_demo && (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() =>
                    setReplyText(
                      `Sample (Simulated): Credit Note CN-DEMO-401 issued for Rs ${Math.round(dp.total_overcharge * 0.5)} against ${dp.dispute_id}.`,
                    )
                  }
                  className="rounded border border-slate-300 bg-slate-50 px-2 py-1 text-[11px] text-slate-700 hover:bg-slate-100"
                >
                  Load Simulated Partial CN Reply
                </button>
                <button
                  type="button"
                  onClick={() => setReplyText('We disagree with Metro ODA claim per carrier policy. Cannot approve.')}
                  className="rounded border border-slate-300 bg-slate-50 px-2 py-1 text-[11px] text-red-700 hover:bg-red-50"
                >
                  Load Simulated Contested Reply
                </button>
              </div>
            )}
            <textarea
              rows={2}
              value={replyText}
              onChange={(e) => setReplyText(e.target.value)}
              placeholder="Paste actual vendor email or WhatsApp reply text..."
              className="mt-2.5 w-full rounded-md border border-slate-300 bg-slate-50 p-2 font-mono text-xs focus:bg-white focus:outline-none"
            />
            <div className="mt-2 flex items-center justify-between">
              <button
                type="button"
                disabled={busyReply || !replyText.trim()}
                onClick={handleSubmitReply}
                className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
              >
                {busyReply ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
                Classify & Log Reply
              </button>
              {dp.reply && (
                <span className="font-mono text-xs font-semibold text-slate-800">
                  {dp.reply.class} {dp.reply.cn_no ? `· ${dp.reply.cn_no}` : ''}
                </span>
              )}
            </div>
            {dp.reply && (
              <div className="mt-2.5 flex items-center gap-1.5 rounded border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-700">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-700" />
                <span>{dp.reply.summary}</span>
              </div>
            )}
          </div>
        </div>

        {/* Right: Dispute Category Summary + Dispatch Composer */}
        <div className="space-y-5 lg:col-span-6">
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">Grouped Claim Schedule</h2>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-1.5 font-medium">Category</th>
                  <th className="py-1.5 font-medium">Clause</th>
                  <th className="py-1.5 text-right font-medium">Lines</th>
                  <th className="py-1.5 text-right font-medium">Claim ₹</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {dp.categories.map((cat) => (
                  <tr key={cat.category}>
                    <td className="py-2 pr-2 font-medium text-slate-900">{cat.label}</td>
                    <td className="py-2 font-mono text-slate-500">
                      {cat.clause_id} (p.{cat.clause_page})
                    </td>
                    <td className="py-2 text-right font-mono tabular">{cat.count}</td>
                    <td className="py-2 text-right font-mono font-semibold tabular text-red-700">{formatINR(cat.overcharge)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">Vendor Dispute Dispatch Composer</h2>
              <div className="flex rounded-md border border-slate-200 bg-slate-100 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setLang('en')}
                  className={`rounded px-2.5 py-1 font-medium ${lang === 'en' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'}`}
                >
                  English Email
                </button>
                <button
                  type="button"
                  onClick={() => setLang('hi')}
                  className={`rounded px-2.5 py-1 font-medium ${lang === 'hi' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'}`}
                >
                  Hindi WhatsApp
                </button>
              </div>
            </div>

            {lang === 'en' && (
              <div className="mt-3 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800">
                <strong>Subject:</strong> {dp.subject}
              </div>
            )}
            <pre className="mt-3 max-h-64 overflow-y-auto whitespace-pre-wrap rounded border border-slate-200 bg-slate-50 p-3 font-mono text-xs text-slate-800">
              {activeDraft}
            </pre>

            <div className="mt-4 space-y-3 border-t border-slate-200 pt-3">
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={copyDraft}
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? 'Copied' : 'Copy Draft'}
                </button>
                {dp.mailto_url && (
                  <a
                    href={dp.mailto_url}
                    onClick={() => handleDispatch('email')}
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 px-3 py-1.5 text-xs font-medium text-slate-900 hover:bg-slate-50"
                  >
                    <Mail className="h-3.5 w-3.5" /> Open Email <ExternalLink className="h-3 w-3 opacity-60" />
                  </a>
                )}
                {dp.whatsapp_url && (
                  <a
                    href={dp.whatsapp_url}
                    target="_blank"
                    rel="noreferrer"
                    onClick={() => handleDispatch('whatsapp')}
                    className="inline-flex items-center gap-1.5 rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-800"
                  >
                    <MessageSquare className="h-3.5 w-3.5" /> WhatsApp <ExternalLink className="h-3 w-3 opacity-80" />
                  </a>
                )}
              </div>

              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  type="url"
                  value={webhookUrl}
                  onChange={(e) => setWebhookUrl(e.target.value)}
                  placeholder="Optional HTTPS Webhook URL (SSRF-guarded, public HTTPS only)"
                  className="flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-xs"
                />
                <button
                  type="button"
                  disabled={busyDispatch}
                  onClick={() => handleDispatch(webhookUrl.trim() ? 'https_webhook' : 'dispute_queue')}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md border border-slate-300 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-200 disabled:opacity-50"
                >
                  {busyDispatch ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Webhook className="h-3.5 w-3.5" />}
                  Submit / Dispatch
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
