"use client";
// Edits one block of the club plan for one group. The server merges settings key by key, so a map such as
// «offers» is always sent whole.
import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { Button, Field, Input, Modal, Textarea } from "@/components/ui";

export type EditPart = "offers" | "actions" | "texts";
const TITLES: Record<EditPart, string> = { offers: "آفرها و مزایا", actions: "کارهای خودکار", texts: "متن‌ها" };

const digits = (v: string) => toAsciiDigits(v).replace(/\D/g, "");

/** number settings of each group; `min` 0 means the action can be switched off */
const NUMBERS: Record<string, { key: string; label: string; min: number; optional?: boolean; hint?: string }[]> = {
  online: [
    { key: "online_next_percent", label: "درصد کد خرید بعدی (سایت)", min: 0, hint: "صفر یعنی کد صادر نشود" },
    { key: "online_next_days", label: "اعتبار کد (روز)", min: 1 },
    { key: "second_purchase_multiplier", label: "ضریب امتیاز خرید دوم", min: 1 },
  ],
  in_person: [
    { key: "thank_you_percent", label: "درصد کد تشکر خرید حضوری", min: 1 },
    { key: "thank_you_days", label: "اعتبار کد (روز)", min: 1 },
  ],
  b2b: [{ key: "b2b_follow_up_days", label: "تماس رضایت، چند روز بعد از خرید", min: 0, optional: true, hint: "خالی یعنی کار تماس ساخته نشود" }],
};

export function PlanEditor({ part, segment, segmentLabel, settings, onClose, onSaved }: {
  part: EditPart; segment: string; segmentLabel: string; settings: any; onClose: () => void; onSaved: () => void;
}) {
  const numbers = NUMBERS[segment] ?? [];
  const [offers, setOffers] = useState<string>((settings.offers?.[segment] ?? []).join("\n"));
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(numbers.map((n) => [n.key, settings[n.key] == null ? "" : String(settings[n.key])])));
  const [milestones, setMilestones] = useState<{ orders: string; reward: string }[]>((settings.milestones ?? []).map((m: any) => ({ orders: String(m.orders), reward: m.reward })));
  const [welcome, setWelcome] = useState<string>(settings.welcome_messages?.[segment] ?? "");
  const [script, setScript] = useState<string>(settings.b2b_call_script ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function changes(): Record<string, unknown> {
    if (part === "offers") return { offers: { ...(settings.offers ?? {}), [segment]: offers.split("\n").map((x) => x.trim()).filter(Boolean) } };
    if (part === "texts") return { welcome_messages: { ...(settings.welcome_messages ?? {}), [segment]: welcome.trim() }, ...(segment === "b2b" ? { b2b_call_script: script.trim() } : {}) };
    const out: Record<string, unknown> = {};
    for (const n of numbers) {
      const v = values[n.key];
      if (v === "") { if (n.optional) out[n.key] = null; continue; }
      if (Number(v) < n.min) throw new Error(`«${n.label}» نباید کمتر از ${faDigits(n.min)} باشد`);
      out[n.key] = Number(v);
    }
    if (segment === "in_person") {
      if (milestones.some((m) => !m.orders !== !m.reward.trim())) throw new Error("هر پاداش، هم شماره‌ی خرید می‌خواهد هم متن");
      out.milestones = milestones.filter((m) => m.orders).map((m) => ({ orders: Number(m.orders), reward: m.reward.trim() }));
    }
    return out;
  }

  async function save() {
    setError(""); setBusy(true);
    try { await api("/club/program", { method: "PUT", json: { settings: changes() } }); onSaved(); }
    catch (e) { setError(e instanceof ApiError || e instanceof Error ? e.message : "خطا در ذخیره"); }
    finally { setBusy(false); }
  }

  return (
    <Modal open onClose={onClose} title={`${TITLES[part]}، مشتریان ${segmentLabel}`}>
      <div className="space-y-3">
        {part === "offers" && <Field label="هر آفر در یک خط">{(a) => <Textarea {...a} rows={12} value={offers} onChange={(e) => setOffers(e.target.value)} />}</Field>}

        {part === "texts" && <>
          <Field label="پیام خوش‌آمدگویی (پیامک می‌شود)" note="{{first_name}} نام مشتری و {{member_no}} شماره عضویت است. خالی یعنی متن پیش‌فرض.">{(a) => <Textarea {...a} rows={4} value={welcome} onChange={(e) => setWelcome(e.target.value)} />}</Field>
          {segment === "b2b" && <Field label="متن تماس رضایت">{(a) => <Textarea {...a} rows={4} value={script} onChange={(e) => setScript(e.target.value)} />}</Field>}
        </>}

        {part === "actions" && <>
          {numbers.map((n) => <Field key={n.key} label={n.label} note={n.hint}>{(a) => <Input {...a} dir="ltr" inputMode="numeric" value={faDigits(values[n.key])} onChange={(e) => setValues({ ...values, [n.key]: digits(e.target.value) })} />}</Field>)}
          {segment === "in_person" && <fieldset className="space-y-2 rounded-lg border border-line p-3">
            <legend className="px-1 text-sm text-hint">پاداش خریدهای حضوری</legend>
            {milestones.map((m, i) => { const set = (patch: Partial<typeof m>) => setMilestones(milestones.map((x, j) => (j === i ? { ...x, ...patch } : x))); return (
              <div key={i} className="flex gap-2">
                <Input aria-label="شماره‌ی خرید" placeholder="خرید چندم" className="!w-24" dir="ltr" inputMode="numeric" value={faDigits(m.orders)} onChange={(e) => set({ orders: digits(e.target.value) })} />
                <Input aria-label="پاداش" placeholder="پاداش" value={m.reward} onChange={(e) => set({ reward: e.target.value })} />
                <Button variant="ghost" size="sm" aria-label="حذف پاداش" onClick={() => setMilestones(milestones.filter((_, j) => j !== i))}><Trash2 size={15} aria-hidden /></Button>
              </div>); })}
            <Button variant="outline" size="sm" onClick={() => setMilestones([...milestones, { orders: "", reward: "" }])}><Plus size={14} aria-hidden /> پاداش جدید</Button>
          </fieldset>}
        </>}

        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button loading={busy} onClick={save}>ذخیره</Button></div>
      </div>
    </Modal>
  );
}
