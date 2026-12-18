// Persian digits and number formatting used everywhere in the UI.
const FA = "۰۱۲۳۴۵۶۷۸۹";

export function faDigits(v: string | number | null | undefined): string {
  if (v === null || v === undefined) return "";
  return String(v).replace(/\d/g, (d) => FA[Number(d)]);
}

export function toAsciiDigits(v: string): string {
  return v
    .replace(/[۰-۹]/g, (d) => String(FA.indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)));
}

// The app-wide display currency (settings → مالی → واحد نمایش, default تومان): one unit for every screen's
// chrome (kanban, lists, dashboards, club...). Printed invoices/quotes format their own amounts server-side and
// are unaffected. Set once per session by <CurrencySync> from the billing settings; never read mid-render elsewhere.
let _displayToman = true;
export function displayToman() { return _displayToman; }
export function setDisplayCurrency(unit: "toman" | "rial") { _displayToman = unit !== "rial"; }

export function money(rials: number | null | undefined, toman?: boolean): string {
  if (rials === null || rials === undefined) return "—";
  const t = toman ?? _displayToman;
  const v = t ? Math.round(rials / 10) : rials;
  return faDigits(v.toLocaleString("en-US").replace(/,/g, "٬")) + (t ? " تومان" : " ریال");
}
