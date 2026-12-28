"use client";
// «شخصی‌سازی»: which tabs, dashboard widgets, order tools and SMS buttons exist, and the follow-up checklist.
import { useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { toAsciiDigits } from "@/lib/fa";
import { Button, Card, Input, Select, Switch, cn } from "@/components/ui";
import { DASHBOARD_WIDGETS, FOLLOWUPS, ORDER_ACTIONS, ORDER_FIELDS, SMS_BUTTONS, type Save } from "./shared";

const CARDS = ["today", "period", "revenue", "average", "overdue", "tasks"];

/** A list of on/off rows; `hidden` holds the keys that are switched off. */
function Switches({ items, hidden, onChange }: { items: [string, string][]; hidden: string[]; onChange: (h: string[]) => void }) {
  return (
    <ul className="grid gap-1.5 sm:grid-cols-2">{items.map(([key, label]) => (
      <li key={key} className="flex items-center gap-3 rounded-xl bg-ov px-3 py-2 text-sm">
        <Switch label={label} checked={!hidden.includes(key)} onChange={(on) => onChange(on ? hidden.filter((k) => k !== key) : [...hidden, key])} />
        <span>{label}</span>
      </li>
    ))}</ul>
  );
}

export function orderedWidgets(saved: string[]): string[] {
  const all = DASHBOARD_WIDGETS.map(([k]) => k);
  return [...saved.filter((k) => all.includes(k)), ...all.filter((k) => !saved.includes(k))];
}

export default function Customize({ s, tabs, save }: { s: any; tabs: [string, string][]; save: Save }) {
  const [ui, setUi] = useState({ ...s.ui, widgets: orderedWidgets(s.ui.widgets) });
  const [sms, setSms] = useState<string[]>(s.customer_sms.hidden_buttons);
  const [builtin, setBuiltin] = useState<Record<string, any>>(s.checklist.builtin);
  const [custom, setCustom] = useState<any[]>(s.checklist.custom);
  const [busy, setBusy] = useState(false);
  const label = Object.fromEntries(DASHBOARD_WIDGETS);
  const set = (key: string, value: unknown) => setUi((u: any) => ({ ...u, [key]: value }));
  const groups: [string, string[]][] = [["کارت‌های آمار", ui.widgets.filter((k: string) => CARDS.includes(k))], ["بخش‌ها", ui.widgets.filter((k: string) => !CARDS.includes(k))]];
  const swap = (a: string, b: string) => set("widgets", ui.widgets.map((k: string) => (k === a ? b : k === b ? a : k)));
  const rule = (key: string) => ({ enabled: true, title: "", shift_hours: 0, ...builtin[key] });
  const setRule = (key: string, patch: object) => setBuiltin({ ...builtin, [key]: { ...rule(key), ...patch } });
  const item = (i: number, patch: object) => setCustom(custom.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  const hours = (v: string) => Number(toAsciiDigits(v).replace(/[^\d-]/g, "")) || 0;

  async function submit() {
    setBusy(true);
    const patch: Record<string, unknown> = { ui, checklist: { builtin, custom } };
    // the SMS buttons reach the running engine, so only send them when they changed
    if (JSON.stringify(sms) !== JSON.stringify(s.customer_sms.hidden_buttons)) patch.customer_sms = { hidden_buttons: sms };
    await save(patch);
    setBusy(false);
  }

  return (
    <div className="space-y-4">
      <Card title="تب‌های صفحه" className="space-y-2"><Switches items={tabs} hidden={ui.hidden_tabs} onChange={(h) => set("hidden_tabs", h)} /></Card>

      <Card title="داشبورد: نمایش و ترتیب بخش‌ها">
        {groups.map(([title, keys]) => (
          <div key={title} className="mb-3 last:mb-0">
            <p className="mb-1.5 text-xs font-bold text-hint">{title}</p>
            <ul className="space-y-1.5">{keys.map((key, i) => {
              const on = !ui.hidden_widgets.includes(key);
              return (
                <li key={key} className="flex items-center gap-3 rounded-xl bg-ov px-3 py-1.5 text-sm">
                  <Switch label={label[key]} checked={on} onChange={(v) => set("hidden_widgets", v ? ui.hidden_widgets.filter((k: string) => k !== key) : [...ui.hidden_widgets, key])} />
                  <span className={cn("flex-1", !on && "text-hint")}>{label[key]}</span>
                  <Button variant="ghost" size="sm" aria-label={`بالا بردن ${label[key]}`} disabled={i === 0} onClick={() => swap(key, keys[i - 1])}><ArrowUp size={15} /></Button>
                  <Button variant="ghost" size="sm" aria-label={`پایین بردن ${label[key]}`} disabled={i === keys.length - 1} onClick={() => swap(key, keys[i + 1])}><ArrowDown size={15} /></Button>
                </li>
              );
            })}</ul>
          </div>
        ))}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="سفارش‌ها: ابزارها"><Switches items={ORDER_ACTIONS} hidden={ui.hidden_order_actions} onChange={(h) => set("hidden_order_actions", h)} /></Card>
        <Card title="سفارش‌ها: اطلاعات هر ردیف"><Switches items={ORDER_FIELDS} hidden={ui.hidden_order_fields} onChange={(h) => set("hidden_order_fields", h)} /></Card>
      </div>

      <Card title="پنل پیامک سفارش‌ها (در CRM و ربات)"><Switches items={SMS_BUTTONS} hidden={sms} onChange={setSms} /></Card>

      <Card title="فعالیت‌های پیگیری هر سفارش" className="space-y-3">
        <p className="text-xs text-hint">روی سفارش‌های تازه اعمال می‌شود. عنوان خالی یعنی همان نام اصلی. «جابه‌جایی» ساعت موعد را جلو (مثبت) یا عقب (منفی) می‌برد.</p>
        <ul className="space-y-2">{FOLLOWUPS.map(([key, name]) => (
          <li key={key} className="grid items-center gap-2 rounded-xl bg-ov p-2 sm:grid-cols-[auto_9rem_minmax(0,1fr)_8rem]">
            <Switch label={name} checked={rule(key).enabled} onChange={(enabled) => setRule(key, { enabled })} />
            <b className="text-sm">{name}</b>
            <Input aria-label={`عنوان دلخواه ${name}`} placeholder="عنوان دلخواه" value={rule(key).title} onChange={(e) => setRule(key, { title: e.target.value })} />
            <Input aria-label={`جابه‌جایی ساعت ${name}`} dir="ltr" placeholder="جابه‌جایی (ساعت)" value={rule(key).shift_hours || ""} onChange={(e) => setRule(key, { shift_hours: hours(e.target.value) })} />
          </li>
        ))}</ul>
        <p className="text-sm font-bold">فعالیت‌های اضافه‌ی خودتان</p>
        <ul className="space-y-2">{custom.map((c, i) => (
          <li key={i} className="grid items-center gap-2 rounded-xl bg-ov p-2 sm:grid-cols-[auto_minmax(0,1fr)_10rem_9rem_auto]">
            <Switch label={c.title || `فعالیت ${i + 1}`} checked={c.enabled} onChange={(enabled) => item(i, { enabled })} />
            <Input aria-label={`عنوان فعالیت اضافه ${i + 1}`} placeholder="عنوان" value={c.title} onChange={(e) => item(i, { title: e.target.value })} />
            <Select aria-label={`نوع فعالیت اضافه ${i + 1}`} value={c.type} onChange={(e) => item(i, { type: e.target.value })}>{FOLLOWUPS.map(([k, l]) => <option key={k} value={k}>از نوع {l}</option>)}</Select>
            <Input aria-label={`چند ساعت بعد از ثبت ${i + 1}`} inputMode="numeric" placeholder="ساعت بعد از ثبت" value={c.after_hours || ""} onChange={(e) => item(i, { after_hours: Math.abs(hours(e.target.value)) })} />
            <Button variant="ghost" aria-label={`حذف فعالیت ${i + 1}`} onClick={() => setCustom(custom.filter((_, j) => j !== i))}><Trash2 size={16} /></Button>
          </li>
        ))}</ul>
        <Button variant="outline" onClick={() => setCustom([...custom, { title: "", after_hours: 24, type: "NEW_CALL", enabled: true }])}><Plus size={16} aria-hidden /> افزودن فعالیت</Button>
      </Card>

      <div className="sticky bottom-20 z-10 flex justify-end md:bottom-3"><Button onClick={submit} loading={busy} className="shadow-lg">ذخیره‌ی شخصی‌سازی</Button></div>
    </div>
  );
}
