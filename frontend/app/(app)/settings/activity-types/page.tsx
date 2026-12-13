"use client";
// Activity types and canned notes (SPEC 5.1). Needs settings.manage to change.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquareQuote, Plus, Trash2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { Button, Card, Input, Select, Switch } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import TypeIcon, { ICON_NAMES } from "@/components/activities/type-icon";

const TH = "whitespace-nowrap p-3 font-bold";

export default function ActivityTypesPage() {
  const qc = useQueryClient();
  const types = useQuery<any>({ queryKey: ["activity-types", "all"], queryFn: () => api("/activity-types?include_inactive=true") });
  const canned = useQuery<any[]>({ queryKey: ["canned-notes"], queryFn: () => api("/canned-notes") });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const reload = () => { qc.invalidateQueries({ queryKey: ["activity-types"] }); qc.invalidateQueries({ queryKey: ["canned-notes"] }); };
  async function save(t: any, data: any) {
    try { await api(`/activity-types/${t.id}`, { method: "PATCH", json: { ...t, outcomes: t.outcomes.map((o: any) => o.value), ...data } }); reload(); setMsg({ ok: true, text: "ذخیره شد" }); }
    catch (e) { setMsg({ ok: false, text: (e as ApiError).message }); }
  }
  const [nt, setNt] = useState({ name: "", icon: "task", color: "#6b5bd6" });
  const [nc, setNc] = useState({ title: "", body: "" });
  const list: any[] = types.data?.types ?? [];
  return (
    <div className="space-y-6">
      <PageHeader title="انواع فعالیت و یادداشت‌های آماده" description="نوع فعالیت‌هایی که تیم ثبت می‌کند (تماس، جلسه، پیگیری…) و متن‌های آماده برای یادداشت سریع." />
      {msg && <p role="status" className={`rounded-lg px-4 py-3 text-sm ${msg.ok ? "bg-success-soft text-success" : "bg-danger-soft text-danger"}`}>{msg.text}</p>}

      <Card title="انواع فعالیت" footer={<p className="text-xs leading-6 text-hint">«ارتباط با مشتری» یعنی انجام این فعالیت، پیگیری دوره‌ای شخص را از نو تنظیم می‌کند و معامله را از حالت فاسد خارج می‌کند.</p>}>
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full text-sm">
            <thead className="bg-card2 text-right text-xs text-hint"><tr><th className={TH}>آیکن</th><th className={TH}>نام</th><th className={TH}>مدت پیش‌فرض (دقیقه)</th><th className={TH}>ارتباط با مشتری</th><th className={TH}>نمایش در فرم</th><th className={TH}>فعال</th></tr></thead>
            <tbody>
              {list.map((t: any) => (
                <tr key={t.id} className={`border-t border-line transition hover:bg-ov ${t.active ? "" : "opacity-60"}`}>
                  <td className="p-3"><div className="flex items-center gap-2"><span className="flex h-10 w-10 items-center justify-center rounded-xl bg-ov"><TypeIcon icon={t.icon} color={t.color} /></span>
                    <Select aria-label={`آیکن ${t.name}`} value={t.icon} onChange={(e) => save(t, { icon: e.target.value })}>{ICON_NAMES.map((i) => <option key={i} value={i}>{i}</option>)}</Select></div></td>
                  <td className="p-3"><Input defaultValue={t.name} aria-label="نام" className="min-w-40 font-bold" onBlur={(e) => e.target.value !== t.name && save(t, { name: e.target.value })} /></td>
                  <td className="p-3"><Input defaultValue={faDigits(t.default_duration_min)} aria-label="مدت" className="w-24 text-center" onBlur={(e) => save(t, { default_duration_min: Number(toAsciiDigits(e.target.value)) || 0 })} /></td>
                  <td className="p-3"><Switch label="ارتباط با مشتری" checked={t.is_contact} onChange={(v) => save(t, { is_contact: v })} /></td>
                  <td className="p-3"><Switch label="نمایش در فرم" checked={t.show_in_form} onChange={(v) => save(t, { show_in_form: v })} /></td>
                  <td className="p-3"><Switch label="فعال" checked={t.active} onChange={(v) => save(t, { active: v })} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <form className="mt-4 flex flex-wrap items-center gap-2 rounded-xl bg-ov p-3" onSubmit={async (e) => { e.preventDefault(); try { await api("/activity-types", { method: "POST", json: nt }); setNt({ name: "", icon: "task", color: "#6b5bd6" }); reload(); } catch (er) { setMsg({ ok: false, text: (er as ApiError).message }); } }}>
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-card"><TypeIcon icon={nt.icon} color={nt.color} /></span>
          <Input value={nt.name} onChange={(e) => setNt({ ...nt, name: e.target.value })} placeholder="نام نوع جدید، مثلاً: بازدید حضوری" aria-label="نام نوع جدید" className="w-64" />
          <Select value={nt.icon} onChange={(e) => setNt({ ...nt, icon: e.target.value })} aria-label="آیکن نوع جدید">{ICON_NAMES.map((i) => <option key={i}>{i}</option>)}</Select>
          <input type="color" value={nt.color} onChange={(e) => setNt({ ...nt, color: e.target.value })} aria-label="رنگ" className="h-10 w-12 cursor-pointer rounded-md" />
          <Button type="submit" disabled={!nt.name.trim()}><Plus size={16} aria-hidden /> افزودن نوع</Button>
        </form>
      </Card>

      <Card title={<span className="flex items-center gap-2"><MessageSquareQuote size={16} aria-hidden /> یادداشت‌های آماده</span>}>
        {(canned.data ?? []).length === 0 ? <p className="mb-3 rounded-xl border border-dashed border-line p-6 text-center text-sm text-hint">هنوز یادداشت آماده‌ای ندارید.</p> :
          <ul className="mb-4 grid gap-2 md:grid-cols-2">
            {(canned.data ?? []).map((c) => (
              <li key={c.id} className="group flex items-start gap-3 rounded-xl border border-line bg-ov p-3 text-sm">
                <div className="min-w-0 flex-1"><b className="block">{c.title}</b><span className="line-clamp-2 text-xs leading-6 text-hint">{c.body}</span></div>
                <button aria-label={`حذف ${c.title}`} className="rounded-md p-1.5 text-hint transition hover:bg-danger-soft hover:text-danger" onClick={async () => { await api(`/canned-notes/${c.id}`, { method: "DELETE" }); reload(); }}><Trash2 size={15} /></button></li>
            ))}
          </ul>}
        <form className="flex flex-wrap gap-2" onSubmit={async (e) => { e.preventDefault(); try { await api("/canned-notes", { method: "POST", json: nc }); setNc({ title: "", body: "" }); reload(); } catch (er) { setMsg({ ok: false, text: (er as ApiError).message }); } }}>
          <Input value={nc.title} onChange={(e) => setNc({ ...nc, title: e.target.value })} placeholder="عنوان" aria-label="عنوان یادداشت آماده" className="w-44" />
          <Input value={nc.body} onChange={(e) => setNc({ ...nc, body: e.target.value })} placeholder="متن یادداشت" aria-label="متن یادداشت آماده" className="min-w-60 flex-1" />
          <Button type="submit" disabled={!nc.title.trim() || !nc.body.trim()}><Plus size={16} aria-hidden /> افزودن</Button>
        </form>
      </Card>
    </div>
  );
}
