"use client";
// Lists used by deals and cases: tags (with color), sources «شیوه آشنایی» (with monthly cost), lost reasons.
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { Button, Card, cn, Input } from "@/components/ui";
import { useLookup } from "@/lib/pipelines";

const TABS = [["tags", "برچسب‌ها"], ["sources", "شیوه‌های آشنایی"], ["lost-reasons", "دلایل شکست"]] as const;

export default function Lookups() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("tags");
  const qc = useQueryClient();
  const list = useLookup(tab);
  const [name, setName] = useState("");
  const [color, setColor] = useState("#2563eb");
  const [cost, setCost] = useState("");
  const [err, setErr] = useState("");
  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api(`/lookups/${tab}`, { method: "POST", json: { name, color: tab === "tags" ? color : undefined, cost_per_month: tab === "sources" && cost ? Number(toAsciiDigits(cost)) : undefined } });
      setName(""); setCost(""); setErr("");
      qc.invalidateQueries({ queryKey: ["lookup", tab] });
    } catch (e) { setErr((e as ApiError).message); }
  }
  async function toggle(o: any) {
    try { await api(`/lookups/${tab}/${o.id}`, { method: "PATCH", json: { name: o.name, archived: !o.archived } }); qc.invalidateQueries({ queryKey: ["lookup", tab] }); }
    catch (e) { setErr((e as ApiError).message); }
  }
  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="text-xl font-bold">فهرست‌های معامله و کارت</h1>
      <div role="tablist" className="flex gap-1">
        {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("rounded-lg px-3 py-1.5 text-sm", tab === k ? "bg-brand text-white" : "bg-white")}>{l}</button>)}
      </div>
      <Card>
        <form onSubmit={add} className="mb-4 flex gap-2">
          <Input required value={name} onChange={(e) => setName(e.target.value)} placeholder="عنوان" aria-label="عنوان" />
          {tab === "tags" && <input type="color" value={color} onChange={(e) => setColor(e.target.value)} aria-label="رنگ" className="h-10 w-12 rounded" />}
          {tab === "sources" && <Input className="w-48" value={cost} onChange={(e) => setCost(e.target.value)} placeholder="هزینه ماهانه (ریال)" aria-label="هزینه ماهانه" />}
          <Button type="submit">افزودن</Button>
        </form>
        {err && <p className="mb-2 text-sm text-red-600" role="alert">{err}</p>}
        <ul className="divide-y text-sm">
          {(list.data ?? []).map((o) => (
            <li key={o.id} className="flex items-center gap-2 py-2">
              {tab === "tags" && <span className="h-4 w-4 rounded-full" style={{ background: o.color }} />}
              <span className={cn("flex-1", o.archived && "text-stone-400 line-through")}>{o.name}</span>
              {tab === "sources" && <span className="text-xs text-stone-500">{o.cost_per_month ? money(o.cost_per_month) + " در ماه" : ""}</span>}
              {tab !== "tags" && <Button variant="ghost" onClick={() => toggle(o)}>{o.archived ? "فعال کردن" : "بایگانی"}</Button>}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-stone-400">{faDigits(list.data?.length ?? 0)} مورد</p>
      </Card>
    </div>
  );
}
