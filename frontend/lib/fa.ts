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

export function money(rials: number | null | undefined, toman = false): string {
  if (rials === null || rials === undefined) return "—";
  const v = toman ? Math.round(rials / 10) : rials;
  return faDigits(v.toLocaleString("en-US").replace(/,/g, "٬")) + (toman ? " تومان" : " ریال");
}
