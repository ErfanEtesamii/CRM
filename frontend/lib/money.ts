// Document totals (SPEC 6.3.1). Must stay byte-for-byte equivalent to backend/app/core/money.py;
// scripts/test-money.mjs checks both against backend/tests/fixtures/totals_cases.json.
export type LineInput = {
  qty: number | string; unit_price: number | string; discount_type?: string; discount_value?: number | string; tax_percent?: number | string;
};

const n = (v: unknown): number => {
  const x = Number(v === null || v === undefined || v === "" ? 0 : v);
  return Number.isFinite(x) ? x : 0;
};

/** Round half up (like Decimal ROUND_HALF_UP); the epsilon absorbs binary floating-point noise at .5 ties. */
export function rnd(x: number): number {
  return x >= 0 ? Math.floor(x + 0.5 + 1e-9) : -Math.floor(-x + 0.5 + 1e-9);
}

export function lineDiscount(l: LineInput): number {
  const gross = n(l.qty) * n(l.unit_price);
  const v = n(l.discount_value);
  const d = l.discount_type === "percent" ? (gross * v) / 100 : v;
  return Math.min(Math.max(d, 0), gross);
}

export function lineAmounts(l: LineInput): { net: number; tax: number; total: number } {
  const gross = n(l.qty) * n(l.unit_price);
  const net = rnd(Math.max(gross - lineDiscount(l), 0));
  const tax = rnd((net * n(l.tax_percent)) / 100);
  return { net, tax, total: net + tax };
}

export function docTotals(lines: LineInput[], shipping = 0, docDiscount = 0) {
  let subtotal = 0, taxTotal = 0;
  for (const l of lines) {
    const a = lineAmounts(l);
    subtotal += a.net;
    taxTotal += a.tax;
  }
  return { subtotal, tax_total: taxTotal, total: subtotal - Math.trunc(n(docDiscount)) + taxTotal + Math.trunc(n(shipping)) };
}

/** Largest discount as a percent: what the approval gate compares with the threshold. */
export function maxDiscountPercent(lines: LineInput[], docDiscount = 0): number {
  let worst = 0, sub = 0;
  for (const l of lines) {
    const gross = n(l.qty) * n(l.unit_price);
    if (gross > 0) worst = Math.max(worst, (lineDiscount(l) * 100) / gross);
    sub += lineAmounts(l).net;
  }
  const dd = Math.trunc(n(docDiscount));
  if (dd && sub + dd > 0) worst = Math.max(worst, (dd * 100) / (sub + dd));
  return worst;
}
