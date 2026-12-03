const inrFormatter = new Intl.NumberFormat('en-IN', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const inrWholeFormatter = new Intl.NumberFormat('en-IN', {
  maximumFractionDigits: 0,
});

export function formatINR(value: number | null | undefined, compact = false): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return '₹0.00';
  if (compact) {
    const abs = Math.abs(n);
    const sign = n < 0 ? '-' : '';
    if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
    if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`;
    return `${sign}₹${inrWholeFormatter.format(Math.round(abs))}`;
  }
  const sign = n < 0 ? '-' : '';
  return `${sign}₹${inrFormatter.format(Math.abs(n))}`;
}

export function formatCount(value: number | null | undefined): string {
  const n = Number(value ?? 0);
  return new Intl.NumberFormat('en-IN').format(Number.isFinite(n) ? n : 0);
}

export function formatPct(value: number | null | undefined, digits = 2): string {
  const n = Number(value ?? 0);
  return `${Number.isFinite(n) ? n.toFixed(digits) : '0.00'}%`;
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}
