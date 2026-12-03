import { useState } from 'react';
import { CheckCircle2, Code2, Copy, Check, FileText, ShieldCheck, AlertTriangle, Sparkles } from 'lucide-react';
import type { AuditRun } from '../types';
import { formatCount, formatINR } from '../utils/format';

interface Props {
  run: AuditRun;
}

export function CompilerView({ run }: Props) {
  const { contract, verification, audit_ms, cache_hit_contract, counts } = run;
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(contract.compiled_code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* clipboard blocked in non-HTTPS contexts */
    }
  };

  return (
    <div className="space-y-6">
      {/* Verification & Compiler Banner */}
      <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-medium uppercase tracking-wider text-[#5A6560]">
              <span>RAME Contract-to-Code Compiler</span>
              <span>•</span>
              <span className="font-mono text-[#14231F]">{contract.contract_id}</span>
              <span>•</span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  contract.compiler_method.startsWith('claude')
                    ? 'bg-[#EFEBE2] text-[#14231F]'
                    : 'bg-[#E9EFEA] text-[#1F4D3F]'
                }`}
              >
                <Sparkles className="h-3 w-3" />
                {contract.compiler_method}
              </span>
              {cache_hit_contract && (
                <span className="rounded-full bg-[#EFEBE2] px-2 py-0.5 text-[11px] text-[#5A6560]">
                  SHA-256 Cache Hit
                </span>
              )}
            </div>
            <h2 className="mt-1.5 font-serif text-2xl font-normal text-[#14231F]">
              {contract.contract_title}
            </h2>
            <p className="mt-0.5 text-sm text-[#5A6560]">
              Vendor: <span className="font-medium text-[#14231F]">{contract.vendor_name}</span>{' '}
              <span className="font-mono text-xs text-[#5A6560]">GSTIN {contract.vendor_gstin}</span>
            </p>
          </div>

          <div
            className={`flex items-center gap-3 rounded-lg border px-4 py-3 ${
              verification.all_passed
                ? 'border-[#C6DACB] bg-[#F1F6F2] text-[#1F4D3F]'
                : 'border-[#E6C5B8] bg-[#FDF4F0] text-[#B4532A]'
            }`}
          >
            {verification.all_passed ? (
              <ShieldCheck className="h-5 w-5 shrink-0" />
            ) : (
              <AlertTriangle className="h-5 w-5 shrink-0" />
            )}
            <div>
              <div className="text-sm font-semibold tabular">
                {verification.passed}/{verification.total} Safety Invariants Verified
              </div>
              <div className="text-xs opacity-85">
                Verified AST before running across {formatCount(counts.total_lines)} lines in {audit_ms.toFixed(1)} ms
              </div>
            </div>
          </div>
        </div>

        {/* Invariant Pills Grid */}
        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {verification.checks.map((chk) => (
            <div
              key={chk.name}
              className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs ${
                chk.passed
                  ? 'border-[#DCE8DF] bg-[#F7FAF8] text-[#14231F]'
                  : 'border-[#E8C5B8] bg-[#FDF4F0] text-[#B4532A]'
              }`}
            >
              <CheckCircle2
                className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${chk.passed ? 'text-[#1F4D3F]' : 'text-[#B4532A]'}`}
              />
              <div className="min-w-0">
                <div className="font-medium">{chk.name}</div>
                <div className="truncate text-[11px] text-[#5A6560]" title={chk.detail}>
                  {chk.detail}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Split Screen: Source PDF Clauses vs Compiled Executable Python */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Contract Clauses + Rate Matrix */}
        <div className="space-y-4 lg:col-span-6">
          <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-[#1F4D3F]" />
                <h3 className="text-sm font-semibold text-[#14231F]">
                  Extracted Legal Clauses (Source PDF)
                </h3>
              </div>
              <span className="rounded-full bg-[#EFEBE2] px-2.5 py-0.5 font-mono text-xs text-[#5A6560]">
                {contract.clauses.length} clauses
              </span>
            </div>

            <div className="space-y-3">
              {contract.clauses.map((cl) => (
                <div
                  key={`${cl.clause_id}-${cl.rule_type}`}
                  className="rounded-lg border border-[#EAE4D8] bg-[#FAF8F4] p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-[#14231F] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[#F7F5F0]">
                        {cl.clause_id}
                      </span>
                      <span className="text-xs font-semibold text-[#14231F]">{cl.title}</span>
                    </div>
                    <div className="flex items-center gap-1.5 text-[11px] text-[#5A6560]">
                      <span className="rounded border border-[#E3DDD1] bg-white px-1.5 py-0.5 font-mono">
                        p. {cl.page}
                      </span>
                      <span className="rounded bg-[#EFEBE2] px-1.5 py-0.5 font-mono">{cl.rule_type}</span>
                    </div>
                  </div>
                  <blockquote className="mt-2 border-l-2 border-[#1F4D3F] pl-3 text-xs italic leading-relaxed text-[#38453F]">
                    "{cl.quote}"
                  </blockquote>
                </div>
              ))}
            </div>
          </div>

          {/* Parsed Commercial Schedule Card */}
          <div className="rounded-xl border border-[#E3DDD1] bg-white p-5 shadow-xs">
            <h3 className="mb-3 text-sm font-semibold text-[#14231F]">
              Normalized Commercial Terms AST
            </h3>
            {contract.contract_type === 'freight_3pl' ? (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Volumetric Divisor</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      L×B×H / {contract.volumetric_divisor}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Fuel Surcharge Cap</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {contract.fuel_cap_pct}% max
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">RTO Policy</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {contract.rto_pct_of_forward}% of Forward
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">ODA Fee Cap</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {formatINR(contract.oda_fee)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">GST Slab (SAC)</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {contract.gst_rate_pct}% ({contract.sac_hsn_code})
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Metro ODA Exempt</div>
                    <div className="truncate font-mono text-xs font-semibold" title={contract.oda_excluded_metro_prefixes.join(', ')}>
                      {contract.oda_excluded_metro_prefixes.join(', ')}
                    </div>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E3DDD1] text-[#5A6560]">
                        <th className="py-1.5 font-medium">Zone</th>
                        <th className="py-1.5 font-medium">Base (0.5 kg)</th>
                        <th className="py-1.5 font-medium">Addl / 0.5 kg</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F0ECE3] font-mono tabular">
                      {Object.entries(contract.zone_rates).map(([z, r]) => (
                        <tr key={z}>
                          <td className="py-1.5 font-semibold text-[#14231F]">{z}</td>
                          <td className="py-1.5">{formatINR(r.base)}</td>
                          <td className="py-1.5">{formatINR(r.addl)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Free Goods Scheme</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      Buy {contract.scheme_buy_qty} Get {contract.scheme_free_qty}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Freight Free Above</div>
                    <div className="font-mono text-sm font-semibold tabular">
                      {formatINR(contract.freight_free_above)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#FAF8F4] p-2.5">
                    <div className="text-[11px] text-[#5A6560]">Volume Tiers</div>
                    <div className="font-mono text-xs font-semibold tabular">
                      {contract.volume_rebates.map((t) => `${t.discount_pct}% ≥ ${t.min_qty}`).join(' · ')}
                    </div>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E3DDD1] text-[#5A6560]">
                        <th className="py-1.5 font-medium">SKU</th>
                        <th className="py-1.5 font-medium">Material</th>
                        <th className="py-1.5 font-medium">Contract Rate</th>
                        <th className="py-1.5 font-medium">HSN / GST</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F0ECE3] tabular">
                      {Object.entries(contract.sku_rates).map(([sku, info]) => (
                        <tr key={sku}>
                          <td className="py-1.5 font-mono font-semibold">{sku}</td>
                          <td className="py-1.5 text-[#38453F]">{info.name}</td>
                          <td className="py-1.5 font-mono">{formatINR(info.unit_rate)}</td>
                          <td className="py-1.5 font-mono text-[#5A6560]">
                            {info.hsn} ({info.gst_pct}%)
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right: Compiled Executable Python Code */}
        <div className="lg:col-span-6">
          <div className="flex h-full flex-col overflow-hidden rounded-xl border border-[#243832] bg-[#14231F] text-[#F7F5F0] shadow-xs">
            <div className="flex items-center justify-between border-b border-[#253B34] px-4 py-3">
              <div className="flex items-center gap-2">
                <Code2 className="h-4 w-4 text-[#8CD3AE]" />
                <span className="font-mono text-xs font-medium text-[#E4EDE7]">
                  compiled_auditor_{contract.contract_id.toLowerCase()}.py
                </span>
              </div>
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1.5 rounded-md border border-[#2E4840] bg-[#1C302A] px-2.5 py-1 text-xs font-medium text-[#DDE7E1] transition hover:bg-[#264139]"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-[#8CD3AE]" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? 'Copied' : 'Copy'}
              </button>
            </div>
            <pre className="flex-1 overflow-x-auto p-4 font-mono text-xs leading-relaxed text-[#E6ECE8]">
              <code>{contract.compiled_code}</code>
            </pre>
            <div className="border-t border-[#253B34] bg-[#101C19] px-4 py-2.5 text-xs text-[#9DB0A8]">
              Compiled once per contract · Executes across {formatCount(counts.total_lines)} invoice lines in{' '}
              <span className="font-mono text-[#8CD3AE]">{audit_ms.toFixed(2)} ms</span> with 0 LLM tokens per row and
              zero floating-point drift.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
