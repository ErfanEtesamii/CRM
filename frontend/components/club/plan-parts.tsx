// Lists of the plan document and the forms for the figures (points, tiers).
import { api } from "@/lib/api";
import { Badge, Empty, cn } from "@/components/ui";
import type { FormSpec } from "./plan-form";

/** the version of the plan document the server knows (backend club/playbook.py) */
export const PLAN_VERSION = 2;
export const lines = (v: string) => v.split("\n").map((x) => x.trim()).filter(Boolean);

const HOW: Record<string, "success" | "warning" | "neutral"> = { "خودکار": "success", "کمپین": "warning", "دستی": "neutral" };

/** A trailing «(خودکار)», «(کمپین)» or «(دستی)» says how a line is carried out and is shown as a badge. */
export function Lines({ items, row }: { items?: string[]; row?: boolean }) {
  if (!items?.length) return <Empty title="هنوز چیزی ثبت نشده است" />;
  return (
    <ul className={cn(row ? "flex flex-wrap gap-2" : "space-y-2")}>
      {items.map((item, i) => {
        const m = item.match(/^(.*?)\s*\((خودکار|کمپین|دستی)\)$/);
        return <li key={i} className={cn("flex items-center justify-between gap-3 border border-line bg-card2 text-sm", row ? "rounded-full px-3 py-1" : "rounded-lg px-3 py-2")}>
          <span>{m ? m[1] : item}</span>{m && <Badge tone={HOW[m[2]]} dot>{m[2]}</Badge>}
        </li>;
      })}
    </ul>
  );
}

const num = (v: string, label: string, min: number) => {
  const n = Number(v);
  if (v === "" || !Number.isFinite(n) || n < min) throw new Error(`مقدار «${label}» درست نیست`);
  return n;
};

/** amounts are typed in Toman; the API speaks Rials */
export function pointsForm(p: any): FormSpec {
  return {
    title: "قواعد امتیاز",
    fields: [
      { key: "earn", label: "هر امتیاز با چند تومان خرید", type: "number", value: String(Math.round(p.earn_rate / 10)) },
      { key: "value", label: "ارزش هر امتیاز (تومان)", type: "number", value: String(Math.round(p.point_value_rials / 10)) },
      { key: "min", label: "کمترین امتیاز قابل مصرف", type: "number", value: String(p.min_redeem_points) },
      { key: "expiry", label: "اعتبار امتیاز (ماه)", type: "number", value: String(p.expiry_months) },
    ],
    save: async (v) => api("/club/program", { method: "PUT", json: {
      earn_rate: num(v.earn, "هر امتیاز با", 1) * 10, point_value_rials: num(v.value, "ارزش هر امتیاز", 1) * 10,
      min_redeem_points: num(v.min, "کمترین امتیاز", 1), expiry_months: num(v.expiry, "اعتبار امتیاز", 1) } }),
  };
}

export function tierForm(t: any): FormSpec {
  return {
    title: `سطح ${t.name}`,
    fields: [
      { key: "name", label: "نام سطح", type: "line", value: t.name },
      { key: "spend", label: "کمترین خرید ۱۲ ماه (تومان)", type: "number", value: String(Math.round(t.min_spend_rials / 10)) },
      { key: "orders", label: "کمترین تعداد سفارش", type: "number", value: String(t.min_orders ?? 0) },
      { key: "multiplier", label: "ضریب امتیاز", type: "number", value: String(t.multiplier), hint: "سطح اعضا با خرید بعدی‌شان دوباره حساب می‌شود." },
    ],
    save: async (v) => {
      if (!v.name.trim()) throw new Error("نام سطح خالی است");
      return api(`/club/tiers/${t.id}`, { method: "PUT", json: { name: v.name.trim(), min_spend_rials: num(v.spend, "کمترین خرید", 0) * 10,
        min_orders: num(v.orders, "تعداد سفارش", 0), multiplier: num(v.multiplier, "ضریب امتیاز", 1) } });
    },
  };
}
