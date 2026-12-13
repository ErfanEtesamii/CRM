"use client";
// Lists used by deals and cases: tags (with color), sources «شیوه آشنایی» (with monthly cost), lost reasons.
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Archive, ArchiveRestore, Megaphone, Plus, Tag, ThumbsDown, type LucideIcon } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { Badge, Button, Card, Empty, Input, ListSkeleton, Num, cn } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { useLookup } from "@/lib/pipelines";

const TABS: readonly [string, string, LucideIcon, string][] = [
  ["tags", "برچسب‌ها", Tag, "برای دسته‌بندی سریع معامله‌ها و کارت‌ها؛ هر برچسب یک رنگ دارد."],
  ["sources", "شیوه‌های آشنایی", Megaphone, "مشتری از کجا آمده؟ هزینه‌ی ماهانه‌ی هر کانال برای گزارش سودآوری لازم است."],
  ["lost-reasons", "دلایل شکست", ThumbsDown, "هنگام ناموفق‌کردن معامله یکی از این دلایل انتخاب می‌شود و در گزارش‌ها می‌آید."],
];

export default function Lookups() {
  const [tab, setTab] = useState<string>("tags");
  const qc = useQueryClient();
  const list = useLookup(tab as any);
  const [name, setName] = useState("");
  const [color, setColor] = useState("#6b5bd6");
  const [cost, setCost] = useState("");
  const [err, setErr] = useState("");
  const cur = TABS.find((t) => t[0] === tab)!;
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
  const items: any[] = list.data ?? [];
  return (
    <div className="space-y-5">
      <PageHeader title="برچسب‌ها و دلایل" description="فهرست‌هایی که در معامله‌ها و کارت‌ها انتخاب می‌شوند." />
      <div role="tablist" className="grid gap-3 sm:grid-cols-3">
        {TABS.map(([k, l, I, d]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={cn("flex items-start gap-3 rounded-2xl border p-4 text-start transition duration-200 hover:-translate-y-0.5 hover:shadow-md", tab === k ? "border-accent bg-brand-soft shadow-sm" : "border-line bg-card")}>
            <span className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-xl", tab === k ? "bg-accent text-on-accent" : "bg-ov text-hint")}><I size={21} aria-hidden /></span>
            <span><span className="block font-extrabold">{l}</span><span className="mt-0.5 block text-xs leading-6 text-hint">{d}</span></span></button>))}
      </div>
      <Card title={<span>{cur[1]} <span className="text-xs font-normal text-hint">({faDigits(items.length)} مورد)</span></span>}>
        <form onSubmit={add} className="mb-4 flex flex-wrap items-center gap-2 rounded-xl bg-ov p-3">
          {tab === "tags" && <input type="color" value={color} onChange={(e) => setColor(e.target.value)} aria-label="رنگ" className="h-10 w-12 cursor-pointer rounded-md" />}
          <Input required value={name} onChange={(e) => setName(e.target.value)} placeholder={tab === "tags" ? "نام برچسب جدید" : tab === "sources" ? "نام کانال، مثلاً: اینستاگرام" : "دلیل جدید، مثلاً: قیمت بالا"} aria-label="عنوان" className="min-w-52 flex-1" />
          {tab === "sources" && <Input className="w-52" value={cost} onChange={(e) => setCost(e.target.value)} placeholder="هزینه ماهانه (ریال)" aria-label="هزینه ماهانه" />}
          <Button type="submit"><Plus size={16} aria-hidden /> افزودن</Button>
        </form>
        {err && <p className="mb-3 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger" role="alert">{err}</p>}
        {list.isLoading ? <ListSkeleton rows={4} /> : items.length === 0 ? <Empty title="هنوز موردی ثبت نشده" hint="از فرم بالا اولین مورد را اضافه کنید." /> : tab === "tags" ? (
          <div className="flex flex-wrap gap-2">{items.map((o) => <span key={o.id} className="inline-flex items-center gap-2 rounded-full border border-line bg-card px-4 py-2 text-sm font-medium shadow-sm"><span className="h-3.5 w-3.5 rounded-full ring-2 ring-card" style={{ background: o.color }} aria-hidden />{o.name}</span>)}</div>
        ) : (
          <ul className="grid gap-2 md:grid-cols-2">
            {items.map((o) => (
              <li key={o.id} className={cn("flex items-center gap-3 rounded-xl border border-line bg-card p-3 text-sm transition hover:shadow-sm", o.archived && "opacity-60")}>
                <span className={cn("min-w-0 flex-1 truncate font-bold", o.archived && "line-through")}>{o.name}</span>
                {tab === "sources" && o.cost_per_month ? <Badge tone="info"><Num>{money(o.cost_per_month)}</Num> / ماه</Badge> : null}
                {o.archived && <Badge>بایگانی</Badge>}
                <Button variant="ghost" size="sm" onClick={() => toggle(o)}>{o.archived ? <><ArchiveRestore size={14} aria-hidden /> فعال کردن</> : <><Archive size={14} aria-hidden /> بایگانی</>}</Button>
              </li>))}
          </ul>)}
      </Card>
    </div>
  );
}
