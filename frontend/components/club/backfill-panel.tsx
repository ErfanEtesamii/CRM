"use client";
// Points for purchases made before the club existed: every rule is chosen here, previewed, then booked.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { addDays, todayIso } from "@/lib/activities";
import { DateField } from "@/components/activities/activity-form";
import { Button, Card, Input, Label, Num } from "@/components/ui";
import { ToggleChip } from "@/components/ui/toggle-chip";

const num = (v: string) => Number(toAsciiDigits(v).replace(/\D/g, "")) || 0;
const grouped = (v: string) => (num(v) ? faDigits(num(v).toLocaleString("en-US")) : "");

function NumberField({ id, label, hint, value, onChange }: { id: string; label: string; hint?: string; value: string; onChange: (v: string) => void }) {
  return (
    <div>
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} inputMode="numeric" value={grouped(value)} onChange={(e) => onChange(String(num(e.target.value) || ""))} className="font-bold" />
      {hint && <p className="mt-1 text-xs text-hint">{hint}</p>}
    </div>
  );
}

export default function BackfillPanel({ program, ok, bad }: { program: any; ok: (t: string) => void; bad: (e: unknown) => void }) {
  const qc = useQueryClient();
  const status = useQuery<any>({ queryKey: ["club-backfill"], queryFn: () => api("/club/backfill") });
  const [toman, setToman] = useState("5000");
  const [from, setFrom] = useState(addDays(todayIso(), -365));
  const [to, setTo] = useState(todayIso());
  const [months, setMonths] = useState(String(program.expiry_months));
  const [expiryFrom, setExpiryFrom] = useState<"purchase" | "today">("purchase");
  const [min, setMin] = useState("");
  const [cap, setCap] = useState("");
  const [tiers, setTiers] = useState<string[]>([]);
  const [mult, setMult] = useState(false);
  const [remind, setRemind] = useState(false);
  const [result, setResult] = useState<{ key: string; data: any } | null>(null);
  const [busy, setBusy] = useState(false);

  const body = { rials_per_point: num(toman) * 10, from_date: from, to_date: to, expiry_months: num(months), expiry_from: expiryFrom,
    min_purchase_rials: num(min) * 10, max_points_per_member: num(cap) || null, tier_ids: tiers, tier_multiplier: mult, expiry_reminders: remind };
  const key = JSON.stringify(body);
  const shown = result?.key === key ? result.data : null;       // any change asks for a new preview
  const valid = num(toman) > 0 && num(months) >= 1 && num(months) <= 60 && from <= to;
  const percent = num(toman) ? (program.point_value_rials / (num(toman) * 10)) * 100 : 0;

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    try { await fn(); } catch (e) { bad(e); } finally { setBusy(false); }
  }
  const preview = () => run(async () => setResult({ key, data: await api("/club/backfill/preview", { method: "POST", json: body }) }));
  const refresh = () => { setResult(null); ["club-backfill", "club-member", "club-person", "club-members", "club-dashboard"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); };
  const apply = () => run(async () => {
    if (!confirm(`برای ${faDigits(shown.members)} عضو، ${faDigits(shown.points)} امتیاز به ارزش ${money(shown.value_rials)} ثبت شود؟`)) return;
    const r = await api("/club/backfill/apply", { method: "POST", json: body });
    refresh(); ok(`ثبت شد: ${faDigits(r.points)} امتیاز برای ${faDigits(r.members)} عضو`);
  });
  const undo = () => run(async () => {
    if (!confirm(`${faDigits(status.data.removable_points)} امتیاز مصرف‌نشده از ${faDigits(status.data.members)} عضو برداشته شود؟`)) return;
    const r = await api("/club/backfill/undo", { method: "POST" });
    refresh(); ok(`برگشت خورد: ${faDigits(r.points)} امتیاز`);
  });

  return (
    <div className="max-w-4xl space-y-4">
      <Card title="امتیاز چطور حساب شود">
        <div className="grid gap-4 md:grid-cols-2">
          <NumberField id="bf-rate" label="هر چند تومان خرید = ۱ امتیاز" value={toman} onChange={setToman}
            hint={`ارزش هر امتیاز ${money(program.point_value_rials)} است، یعنی حدود ${faDigits(Number(percent.toFixed(2)))}٪ از خرید`} />
          <NumberField id="bf-min" label="حداقل مبلغ هر خرید (تومان)" value={min} onChange={setMin} hint="خالی یعنی همه‌ی خریدها" />
          <NumberField id="bf-cap" label="سقف امتیاز هر عضو" value={cap} onChange={setCap} hint="خالی یعنی بدون سقف. خریدهای جدیدتر اول حساب می‌شوند" />
          <NumberField id="bf-months" label="اعتبار امتیاز (ماه، از ۱ تا ۶۰)" value={months} onChange={setMonths} />
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2 text-sm"><span className="text-hint">اعتبار از</span>
          <ToggleChip checked={expiryFrom === "purchase"} onChange={() => setExpiryFrom("purchase")}>تاریخ خرید</ToggleChip>
          <ToggleChip checked={expiryFrom === "today"} onChange={() => setExpiryFrom("today")}>امروز</ToggleChip></div>
      </Card>

      <Card title="کدام خریدها و کدام اعضا">
        <div className="flex flex-wrap gap-6">
          <div><Label>خریدها از تاریخ</Label><DateField value={from} onChange={setFrom} /></div>
          <div><Label>تا تاریخ</Label><DateField value={to} onChange={setTo} /></div>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2 text-sm"><span className="text-hint">سطح اعضا</span>
          <ToggleChip checked={tiers.length === 0} onChange={() => setTiers([])}>همه</ToggleChip>
          {program.tiers.map((t: any) => <ToggleChip key={t.id} checked={tiers.includes(t.id)}
            onChange={(on) => setTiers(on ? [...tiers, t.id] : tiers.filter((x) => x !== t.id))}>{t.name}</ToggleChip>)}</div>
        <div className="mt-3 flex flex-wrap gap-2">
          <ToggleChip checked={mult} onChange={setMult}>ضریب سطح هم اعمال شود</ToggleChip>
          <ToggleChip checked={remind} onChange={setRemind}>پیامک یادآور انقضا ارسال شود</ToggleChip>
        </div>
      </Card>

      <Button size="lg" variant="secondary" disabled={!valid} loading={busy} onClick={preview}>محاسبه‌ی پیش‌نمایش</Button>

      {shown && <Card title="پیش‌نمایش، هنوز چیزی ثبت نشده">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {([["عضو", faDigits(shown.members)], ["خرید", faDigits(shown.purchases)], ["امتیاز", faDigits(shown.points.toLocaleString("en-US"))], ["تعهد تخفیف", money(shown.value_rials)]] as const).map(([l, v]) =>
            <div key={l} className="rounded-lg bg-ov p-3"><div className="text-xs text-hint">{l}</div><div className="text-base font-extrabold"><Num>{v}</Num></div></div>)}
        </div>
        <p className="mt-3 text-xs text-hint">حساب نشده‌ها: {faDigits(shown.skipped.already_rewarded)} قبلا امتیاز گرفته، {faDigits(shown.skipped.below_minimum)} کمتر از حداقل، {faDigits(shown.skipped.expired)} منقضی، {faDigits(shown.skipped.capped)} بالاتر از سقف</p>
        {shown.top.length > 0 && <><h3 className="mt-4 text-sm font-bold">بیشترین امتیازها</h3>
          <ul className="divide-y divide-line text-sm">{shown.top.map((t: any) => <li key={t.id} className="flex justify-between gap-3 py-1.5"><span>{t.name}</span><Num>{faDigits(t.points.toLocaleString("en-US"))}</Num></li>)}</ul></>}
        <Button size="lg" className="mt-4" disabled={shown.points === 0} loading={busy} onClick={apply}>ثبت امتیازها</Button>
      </Card>}

      {status.data?.removable_rows > 0 && <Card title="برگشت">
        <p className="text-sm text-hint">{faDigits(status.data.removable_points)} امتیاز ثبت‌شده از این صفحه هنوز مصرف نشده است. برای تغییر قوانین، اول برگردانید و دوباره ثبت کنید.</p>
        <Button variant="danger" className="mt-3" loading={busy} onClick={undo}>برگرداندن امتیازها</Button>
      </Card>}
    </div>
  );
}
