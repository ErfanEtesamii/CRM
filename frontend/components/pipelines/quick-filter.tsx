"use client";
// «فیلتر سریع» panel (SPEC 4.2.3): tabs فیلترها / مسئول; maps to the shared filter engine on the server.
import { useState } from "react";
import { X } from "lucide-react";
import { Button, cn, Select } from "@/components/ui";
import { useLookup, useUsers, type Kind, type Quick } from "@/lib/pipelines";

const CREATED = [["", "هر زمان"], ["7", "یک هفته اخیر"], ["14", "دو هفته اخیر"], ["30", "یک ماه اخیر"], ["90", "سه ماه اخیر"], ["180", "شش ماه اخیر"]];

export default function QuickFilter({ kind, value, onChange, onClose, onAdvanced }: {
  kind: Kind; value: Quick; onChange: (q: Quick) => void; onClose: () => void; onAdvanced: () => void;
}) {
  const [tab, setTab] = useState<"filters" | "owner">("filters");
  const tags = useLookup("tags");
  const sources = useLookup("sources");
  const users = useUsers();
  const set = (k: keyof Quick, v: any) => onChange({ ...value, [k]: v });
  const toggle = (k: "tag_ids" | "source_ids" | "owner_ids" | "status", id: string) => {
    const cur = (value[k] as string[]) || [];
    set(k, cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]);
  };
  const statuses = kind === "deal" ? [["open", "جاری"], ["won", "موفق"], ["lost", "ناموفق"]] : [["open", "باز"], ["closed", "بسته"]];
  return (
    <aside className="w-72 shrink-0 space-y-3 rounded-xl border border-stone-200 bg-white p-3 text-sm dark:border-stone-700 dark:bg-stone-900" aria-label="فیلتر سریع">
      <div className="flex items-center justify-between">
        <div className="flex gap-1" role="tablist">
          {([["filters", "فیلترها"], ["owner", "مسئول"]] as const).map(([k, l]) => (
            <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
              className={cn("rounded-lg px-3 py-1", tab === k ? "bg-brand-soft text-brand" : "hover:bg-stone-100")}>{l}</button>
          ))}
        </div>
        <button onClick={onClose} aria-label="بستن"><X size={16} /></button>
      </div>
      {tab === "filters" ? (
        <div className="space-y-3">
          <div>
            <p className="mb-1 text-stone-500">برچسب</p>
            <div className="flex flex-wrap gap-1">
              {(tags.data ?? []).map((t) => (
                <button key={t.id} onClick={() => toggle("tag_ids", t.id)}
                  className={cn("rounded-full border px-2 py-0.5 text-xs", value.tag_ids?.includes(t.id) && "border-transparent text-white")}
                  style={value.tag_ids?.includes(t.id) ? { background: t.color } : { borderColor: t.color, color: t.color }}>{t.name}</button>
              ))}
            </div>
            <label className="mt-1 flex items-center gap-2"><input type="checkbox" checked={!!value.no_tag} onChange={(e) => set("no_tag", e.target.checked)} /> بدون برچسب</label>
          </div>
          <div>
            <p className="mb-1 text-stone-500">شیوه آشنایی</p>
            <div className="flex flex-wrap gap-1">
              {(sources.data ?? []).filter((s) => !s.archived).map((s) => (
                <button key={s.id} onClick={() => toggle("source_ids", s.id)}
                  className={cn("rounded-full border px-2 py-0.5 text-xs", value.source_ids?.includes(s.id) && "bg-brand text-white")}>{s.name}</button>
              ))}
            </div>
          </div>
          <div>
            <p className="mb-1 text-stone-500">زمان ثبت</p>
            <Select className="w-full" value={value.created_days ? String(value.created_days) : ""} aria-label="زمان ثبت"
              onChange={(e) => set("created_days", e.target.value ? Number(e.target.value) : null)}>
              {CREATED.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
          </div>
          <div>
            <p className="mb-1 text-stone-500">نوع</p>
            <div className="flex gap-3">
              {statuses.map(([v, l]) => (
                <label key={v} className="flex items-center gap-1"><input type="checkbox" checked={!!value.status?.includes(v)} onChange={() => toggle("status", v)} /> {l}</label>
              ))}
            </div>
            <p className="mt-1 text-xs text-stone-400">در نمای کاریز فقط موارد جاری نمایش داده می‌شوند.</p>
          </div>
          <label className="flex items-center gap-2"><input type="checkbox" checked={!!value.no_activity} onChange={(e) => set("no_activity", e.target.checked)} /> {kind === "deal" ? "معاملاتی" : "کارت‌هایی"} که فعالیتی روی آن‌ها نیست</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={!!value.rotten} onChange={(e) => set("rotten", e.target.checked)} /> نمایش {kind === "deal" ? "معاملات" : "کارت‌های"} فاسد شده</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={!!value.stagnant} onChange={(e) => set("stagnant", e.target.checked)} /> راکد</label>
        </div>
      ) : (
        <div className="max-h-80 space-y-1 overflow-auto">
          <label className="flex items-center gap-2"><input type="checkbox" checked={!!value.owner_ids?.includes("me")} onChange={() => toggle("owner_ids", "me")} /> خودم</label>
          {(users.data ?? []).filter((u) => u.is_active).map((u) => (
            <label key={u.id} className="flex items-center gap-2"><input type="checkbox" checked={!!value.owner_ids?.includes(u.id)} onChange={() => toggle("owner_ids", u.id)} /> {u.full_name}</label>
          ))}
        </div>
      )}
      <div className="flex justify-between border-t pt-2">
        <Button variant="ghost" onClick={() => onChange({})}>پاک کردن فیلتر</Button>
        <Button variant="outline" onClick={onAdvanced}>فیلتر پیشرفته</Button>
      </div>
    </aside>
  );
}
