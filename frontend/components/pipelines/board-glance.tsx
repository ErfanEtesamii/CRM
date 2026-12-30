// Short money amounts for tiles and reports.
import { displayToman, faDigits } from "@/lib/fa";

/** «۱۵٫۲ میلیون تومان»: short amounts for tiles, in the app's display currency */
export function shortMoney(rials: number): string {
  const toman = displayToman();
  const t = toman ? Math.round((rials || 0) / 10) : rials || 0;
  return `${shortNum(t)} ${toman ? "تومان" : "ریال"}`;
}
function shortNum(t: number): string {
  const f = (v: number) => faDigits(v.toFixed(v >= 100 ? 0 : 1).replace(/\.0$/, ""));
  if (t >= 1e9) return `${f(t / 1e9)} میلیارد`;
  if (t >= 1e6) return `${f(t / 1e6)} میلیون`;
  if (t >= 1e3) return `${f(t / 1e3)} هزار`;
  return faDigits(t);
}
