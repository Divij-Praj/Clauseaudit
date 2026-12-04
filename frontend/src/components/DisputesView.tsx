import { useEffect, useState } from 'react';
import {
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  IndianRupee,
  Loader2,
  Mail,
  MessageSquare,
  Send,
  ShieldCheck,
  Webhook,
} from 'lucide-react';
import { api } from '../api';
import type { AuditRun } from '../types';
import { formatCount, formatINR } from '../utils/format';

interface Props {
  run: AuditRun;
  onDispatch: (channel: string, webhookUrl: string) => Promise<void>;
  onVendorReply: (text: string) => Promise<void>;
  onReconcile: (settlementRef: string) => Promise<void>;
}

const STAGE_STEPS = [
  { key: 'VALIDATED', label: 'Validated' },
  { key: 'SUBMITTED', label: 'Submitted' },
  { key: 'VENDOR_ACCEPTED', label: 'Accepted' },
  { key: 'CN_ISSUED', label: 'CN Issued' },
  { key: 'FEE_EARNED', label: 'Cash Realized & Fee Earned' },
];

export function DisputesView({ run, onDispatch, onVendorReply, onReconcile }: Props) {
  const dp = run.dispute_pack;
  const [lang, setLang] = useState<'en' | 'hi'>('en');
  const [copied, setCopied] = useState(false);
  const [webhookUrl, setWebhookUrl] = useState('');
  const [busyDispatch, setBusyDispatch] = useState(false);
  const [replyText, setReplyText] = useState('');
  const [busyReply, setBusyReply] = useState(false);
  const [settlementRef, setSettlementRef] = useState('NEFT-SETTLE-2026-11');
  const [busyReconcile, setBusyReconcile] = useState(false);

  useEffect(() => {
    if (dp) {
      setReplyText(
        `Namaste ji, accounts verified ${dp.dispute_id}. Credit Note CN-2026-8842 issue kar diya hai for Rs ${dp.total_overcharge.toFixed(2)} — next fortnightly settlement me adjust ho jayega.`,
      );
    }
  }, [run.run_id, dp?.dispute_id, dp?.total_overcharge]);

  if (!dp) {
    return (
      <div className="rounded-xl border border-[#E3DDD1] bg-white p-10 text-center text-sm text-[#5A6560]">
        Zero actionable overcharges detected in this billing cycle — no Debit Note schedule needed.
      </div>
    );
  }

  const activeDraft = lang === 'en' ? dp.email_body : dp.whatsapp_hi;
  const stage = run.economics.recovery_stage || dp.recovery_stage || 'VALIDATED';
  const stageOrder = ['DETECTED', 'VALIDATED', 'SUBMITTED', 'VENDOR_ACCEPTED', 'CN_ISSUED', 'CN_UTILIZED', 'CASH_REALIZED', 'FEE_EARNED'];
  const stageIdx = Math.max(0, stageOrder.indexOf(stage));
  const cnIssued = run.economics.cn_issued_amount ?? dp.cn_issued_amount ?? 0;
  const cashRealized = run.economics.cash_realized_amount ?? dp.cash_realized_amount ?? 0;
  const feePending = run.economics.firm_contingency_pending ?? dp.firm_contingency_pending ?? 0;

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

  const handleReconcile = async () => {
    setBusyReconcile(true);
    try {
      await onReconcile(settlementRef.trim() || 'NEFT-SETTLE-2026-11');
    } finally {
      setBusyReconcile(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* 8-Stage Recovery Realization Ledger */}
      <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs text-[#5A6560]">
              <span className="font-mono font-semibold text-[#14231F]">{dp.dispute_id}</span>
              <span>•</span>
              <span>Debit Note Ledger for {dp.vendor_name}</span>
              <span>•</span>
              <span className="rounded-full bg-[#EFEBE2] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[#14231F]">
                {dp.dispatch_status}
              </span>
            </div>
            <h2 className="mt-1 font-serif text-2xl text-[#14231F]">
              Recovery Realization Ledger ({formatCount(dp.flagged_lines)} Eligible Claims)
            </h2>
          </div>

          <a
            href={api.exportUrl(run.run_id)}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#1F4D3F] px-4 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-[#16382D]"
          >
            <Download className="h-4 w-4" />
            Download 5-Sheet CA Excel (.xlsx)
          </a>
        </div>

        {/* Visual Recovery Stage Progression */}
        <div className="mt-4 flex flex-wrap items-center gap-2 rounded-lg border border-[#EAE4D8] bg-[#FAF8F4] px-3.5 py-2.5 text-[11px]">
          <span className="mr-1 font-semibold uppercase tracking-wider text-[#5A6560]">Stage:</span>
          {STAGE_STEPS.map((st, idx) => {
            const done = stageIdx >= stageOrder.indexOf(st.key);
            return (
              <div key={st.key} className="flex items-center gap-1.5">
                {idx > 0 && <span className="text-[#C7BEB0]">→</span>}
                <span
                  className={`rounded-full px-2.5 py-0.5 font-mono font-medium ${
                    done ? 'bg-[#1F4D3F] text-white' : 'bg-white text-[#7B8580] ring-1 ring-[#E3DDD1]'
                  }`}
                >
                  {st.label}
                </span>
              </div>
            );
          })}
        </div>

        {/* Separate Cards: Disputed -> CN Issued != Cash Realized -> Fee Payable */}
        <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="rounded-lg border border-[#E8E2D6] bg-[#FAF8F4] p-3.5">
            <div className="text-[11px] uppercase tracking-wider text-[#5A6560]">Claim Filed (80/20 Pool)</div>
            <div className="mt-1 font-mono text-lg font-semibold tabular text-[#B4532A]">
              {formatINR(dp.total_overcharge)}
            </div>
            <div className="text-[11px] text-[#5A6560] tabular">Client 80%: {formatINR(dp.client_net_80pct)}</div>
          </div>
          <div className="rounded-lg border border-[#E8E2D6] bg-[#FAF8F4] p-3.5">
            <div className="text-[11px] uppercase tracking-wider text-[#5A6560]">Credit Note Issued</div>
            <div className="mt-1 font-mono text-lg font-semibold tabular text-[#14231F]">
              {formatINR(cnIssued)}
            </div>
            <div className="text-[11px] text-[#5A6560]">Document only — not yet utilized</div>
          </div>
          <div
            className={`rounded-lg border p-3.5 ${
              cashRealized > 0 ? 'border-[#B6D5C0] bg-[#EEF6F0]' : 'border-[#E8E2D6] bg-[#FAF8F4]'
            }`}
          >
            <div className="text-[11px] uppercase tracking-wider text-[#5A6560]">Cash Realized (Settled)</div>
            <div className="mt-1 font-mono text-lg font-semibold tabular text-[#1F4D3F]">
              {formatINR(cashRealized)}
            </div>
            <div className="text-[11px] text-[#5A6560] truncate">
              {dp.settlement_ref ? `Ref: ${dp.settlement_ref}` : 'Awaiting settlement adjustment'}
            </div>
          </div>
          <div
            className={`rounded-lg border p-3.5 ${
              run.economics.firm_contingency_earned > 0
                ? 'border-[#B6D5C0] bg-[#EEF6F0]'
                : 'border-[#E8E2D6] bg-[#FAF8F4]'
            }`}
          >
            <div className="text-[11px] uppercase tracking-wider text-[#5A6560]">Firm Fee Earned (20%)</div>
            <div className="mt-1 font-mono text-lg font-semibold tabular text-[#1F4D3F]">
              {formatINR(run.economics.firm_contingency_earned)}
            </div>
            <div className="text-[11px] text-[#5A6560] tabular">
              Pending Util.: {formatINR(feePending)}
            </div>
          </div>
        </div>
      </div>

      {/* Two Columns: Category Schedule & Closed-Loop Settlement + Composer */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-6">
          <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
            <h3 className="mb-3 text-sm font-semibold text-[#14231F]">
              Itemized Breach Schedule (Grouped by Clause)
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E3DDD1] text-[#5A6560]">
                    <th className="py-2 font-medium">Overcharge Category</th>
                    <th className="py-2 font-medium">Clause</th>
                    <th className="py-2 text-right font-medium">Lines</th>
                    <th className="py-2 text-right font-medium">Claim ₹</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F0ECE3]">
                  {dp.categories.map((cat) => (
                    <tr key={cat.category}>
                      <td className="py-2.5 pr-2">
                        <div className="font-medium text-[#14231F]">{cat.label}</div>
                        <div className="font-mono text-[10px] text-[#7B8580]">
                          e.g. {cat.samples.join(', ')}
                        </div>
                      </td>
                      <td className="py-2.5 font-mono text-[11px] text-[#5A6560]">
                        {cat.clause_id} (p.{cat.clause_page})
                      </td>
                      <td className="py-2.5 text-right font-mono tabular">{cat.count}</td>
                      <td className="py-2.5 text-right font-mono font-semibold tabular text-[#B4532A]">
                        {formatINR(cat.overcharge)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Closed-Loop Vendor Reply + CN Utilization Settlement Step */}
          <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
            <div className="flex items-center gap-2">
              <IndianRupee className="h-4 w-4 text-[#1F4D3F]" />
              <h3 className="text-sm font-semibold text-[#14231F]">
                Step 1: Vendor Reply Webhook → Step 2: Settlement Realization
              </h3>
            </div>
            <p className="mt-1 text-xs text-[#5A6560]">
              Issuing a Credit Note moves funds to <code className="font-mono">CN_ISSUED</code> (Pending Utilization). ClauseAudit recognizes its 20% fee only after reconciling CN utilization (<code className="font-mono">POST /v1/disputes/reconcile</code>).
            </p>

            <div className="mt-3 flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() =>
                  setReplyText(
                    `Namaste ji, accounts checked ${dp.dispute_id}. Credit Note CN-2026-8842 issue kar diya hai for Rs ${dp.total_overcharge.toFixed(2)} — next cycle me adjust.`,
                  )
                }
                className="rounded-full border border-[#DDD6C8] bg-[#FAF8F4] px-2.5 py-1 text-[11px] font-medium text-[#14231F] hover:bg-[#EFEBE2]"
              >
                Preset: Hinglish Credit Note
              </button>
              <button
                type="button"
                onClick={() =>
                  setReplyText(
                    'We disagree with ODA waiver, charges apply per March circular. Cannot approve credit note.',
                  )
                }
                className="rounded-full border border-[#DDD6C8] bg-[#FAF8F4] px-2.5 py-1 text-[11px] font-medium text-[#B4532A] hover:bg-[#FDF4F0]"
              >
                Preset: Vendor Contested
              </button>
            </div>

            <textarea
              rows={3}
              value={replyText}
              onChange={(e) => setReplyText(e.target.value)}
              className="mt-3 w-full rounded-lg border border-[#DDD6C8] bg-[#FAF8F4] p-2.5 font-mono text-xs text-[#14231F] focus:border-[#1F4D3F] focus:bg-white focus:outline-none"
            />
            <div className="mt-2.5 flex items-center justify-between gap-2">
              <button
                type="button"
                disabled={busyReply}
                onClick={handleSubmitReply}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#14231F] px-3.5 py-2 text-xs font-medium text-white transition hover:bg-[#1F4D3F] disabled:opacity-50"
              >
                {busyReply ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
                Process Vendor Reply
              </button>
              {dp.reply && (
                <span
                  className={`rounded-full px-2.5 py-1 font-mono text-[11px] font-semibold ${
                    dp.reply.class === 'CN_ISSUED' || dp.reply.class === 'ACCEPTED'
                      ? 'bg-[#EAF3EC] text-[#1F4D3F]'
                      : 'bg-[#FBECE6] text-[#B4532A]'
                  }`}
                >
                  {dp.reply.class} {dp.reply.cn_no ? `· ${dp.reply.cn_no}` : ''}
                </span>
              )}
            </div>

            {dp.reply && (
              <div className="mt-3 space-y-2.5 rounded-lg border border-[#D7E4DB] bg-[#F5F9F6] p-3 text-xs">
                <div className="flex items-center gap-1.5 font-semibold text-[#1F4D3F]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {dp.reply.summary}
                </div>
                {cnIssued > 0 && cashRealized === 0 && (
                  <div className="flex flex-col gap-2 border-t border-[#D7E4DB] pt-2.5 sm:flex-row">
                    <input
                      type="text"
                      value={settlementRef}
                      onChange={(e) => setSettlementRef(e.target.value)}
                      placeholder="Settlement / UTR Ref"
                      className="flex-1 rounded border border-[#C6DACB] bg-white px-2.5 py-1.5 font-mono text-xs"
                    />
                    <button
                      type="button"
                      disabled={busyReconcile}
                      onClick={handleReconcile}
                      className="inline-flex items-center justify-center gap-1.5 rounded bg-[#1F4D3F] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#16382D] disabled:opacity-50"
                    >
                      {busyReconcile ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ShieldCheck className="h-3.5 w-3.5" />}
                      Reconcile Settlement & Earn Fee
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right: Composer & Dispatch */}
        <div className="lg:col-span-6">
          <div className="flex h-full flex-col rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[#14231F]">Dispute Dispatch Composer</h3>
              <div className="flex items-center gap-1 rounded-lg bg-[#F3EFE6] p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setLang('en')}
                  className={`rounded-md px-2.5 py-1 font-medium transition ${
                    lang === 'en' ? 'bg-white text-[#14231F] shadow-xs' : 'text-[#5A6560]'
                  }`}
                >
                  English Email
                </button>
                <button
                  type="button"
                  onClick={() => setLang('hi')}
                  className={`rounded-md px-2.5 py-1 font-medium transition ${
                    lang === 'hi' ? 'bg-white text-[#14231F] shadow-xs' : 'text-[#5A6560]'
                  }`}
                >
                  Hindi / Hinglish WhatsApp
                </button>
              </div>
            </div>

            {lang === 'en' && (
              <div className="mt-3 rounded-lg border border-[#EAE4D8] bg-[#FAF8F4] px-3 py-2 text-xs">
                <span className="font-medium text-[#5A6560]">Subject: </span>
                <span className="font-medium text-[#14231F]">{dp.subject}</span>
              </div>
            )}

            <pre className="mt-3 flex-1 whitespace-pre-wrap rounded-lg border border-[#EAE4D8] bg-[#FDFCF9] p-3.5 font-mono text-xs leading-relaxed text-[#222F2A]">
              {activeDraft}
            </pre>

            <div className="mt-4 space-y-3 border-t border-[#EEE9DE] pt-3">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={copyDraft}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#DDD6C8] bg-[#FAF8F4] px-3 py-2 text-xs font-medium text-[#14231F] hover:bg-[#EFEBE2]"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-[#1F4D3F]" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? 'Copied Draft' : 'Copy Draft'}
                </button>
                <a
                  href={dp.mailto_url}
                  onClick={() => handleDispatch('email')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#14231F] px-3 py-2 text-xs font-medium text-[#14231F] hover:bg-[#F3EFE6]"
                >
                  <Mail className="h-3.5 w-3.5" />
                  Open Email Draft
                  <ExternalLink className="h-3 w-3 opacity-60" />
                </a>
                {dp.whatsapp_url && (
                  <a
                    href={dp.whatsapp_url}
                    target="_blank"
                    rel="noreferrer"
                    onClick={() => handleDispatch('whatsapp')}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#1F4D3F] px-3 py-2 text-xs font-medium text-white hover:bg-[#16382D]"
                  >
                    <MessageSquare className="h-3.5 w-3.5" />
                    Send WhatsApp
                    <ExternalLink className="h-3 w-3 opacity-80" />
                  </a>
                )}
              </div>

              <div className="flex flex-col gap-2 sm:flex-row">
                <div className="relative flex-1">
                  <Webhook className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#5A6560]" />
                  <input
                    type="url"
                    value={webhookUrl}
                    onChange={(e) => setWebhookUrl(e.target.value)}
                    placeholder="Optional n8n / Slack Webhook URL (leave blank to queue)"
                    className="w-full rounded-lg border border-[#DDD6C8] bg-[#FAF8F4] py-2 pl-8 pr-3 text-xs text-[#14231F] focus:border-[#1F4D3F] focus:bg-white focus:outline-none"
                  />
                </div>
                <button
                  type="button"
                  disabled={busyDispatch}
                  onClick={() => handleDispatch(webhookUrl.trim() ? 'n8n_webhook' : 'dispute_queue')}
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#1F4D3F] bg-[#F1F6F2] px-3.5 py-2 text-xs font-semibold text-[#1F4D3F] hover:bg-[#E2EFE6] disabled:opacity-50"
                >
                  {busyDispatch ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Webhook className="h-3.5 w-3.5" />}
                  Trigger n8n / Queue
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
