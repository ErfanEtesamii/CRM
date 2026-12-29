"use client";
// Person / company groups (گروه‌بندی) management.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Plus, Trash2, UserRound, Users } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Button, Card, Empty, Input, ListSkeleton, Tabs } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

export default function GroupsPage() {
  const qc = useQueryClient();
  const [entity, setEntity] = useState<"person" | "company">("person");
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const list = useQuery({ queryKey: ["contact-groups", entity], queryFn: () => api(`/contact-groups?entity=${entity}`) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["contact-groups", entity] });
  async function add() {
    try { await api("/contact-groups", { method: "POST", json: { entity, name } }); setName(""); setErr(""); refresh(); } catch (e) { setErr((e as ApiError).message); }
  }
  const items: any[] = (list.data as any[]) ?? [];
  const Icon = entity === "person" ? UserRound : Building2;
  return (
    <div className="space-y-5">
      <PageHeader title="گروه‌بندی" description="اشخاص و شرکت‌ها را در گروه‌هایی مثل «مشتری وفادار» یا «عمده‌فروش» دسته‌بندی کنید تا پیدا کردنشان آسان شود."
        tabs={<Tabs value={entity} onChange={setEntity} items={[{ key: "person", label: "اشخاص" }, { key: "company", label: "شرکت‌ها" }]} />} />
      <Card className="flex flex-wrap gap-2">
        <Input className="min-w-52 flex-1" placeholder={entity === "person" ? "نام گروه جدید اشخاص" : "نام گروه جدید شرکت‌ها"} value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && name.trim().length >= 2 && add()} aria-label="نام گروه جدید" />
        <Button onClick={add} disabled={name.trim().length < 2}><Plus size={16} aria-hidden /> افزودن گروه</Button>
      </Card>
      {err && <p role="alert" className="rounded-lg bg-danger-soft px-4 py-3 text-sm text-danger">{err}</p>}
      {list.isLoading ? <ListSkeleton rows={3} /> : items.length === 0 ? <Card tone="flat"><Empty icon={<Users size={22} />} title="هنوز گروهی نساخته‌اید" hint="اولین گروه را از کادر بالا بسازید." /></Card> : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {items.map((g: any) => (
            <div key={g.id} className="group flex items-center gap-3 rounded-2xl border border-line bg-card p-4 shadow-sm transition duration-200 hover:-translate-y-0.5 hover:shadow-md">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand" aria-hidden><Icon size={20} /></span>
              <div className="min-w-0 flex-1"><div className="truncate font-bold">{g.name}</div><Badge tone="neutral">{faDigits(g.count)} عضو</Badge></div>
              <button aria-label={`حذف ${g.name}`} className="rounded-md p-2 text-hint transition hover:bg-danger-soft hover:text-danger" onClick={async () => { if (confirm(`گروه «${g.name}» حذف شود؟ اعضا حذف نمی‌شوند.`)) { await api(`/contact-groups/${g.id}`, { method: "DELETE" }); refresh(); } }}><Trash2 size={17} /></button>
            </div>))}
        </div>)}
    </div>
  );
}
