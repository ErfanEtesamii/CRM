"use client";
// Activity types and canned notes (SPEC 5.1). Needs settings.manage to change.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { Button, Card, Input, Select } from "@/components/ui";
import TypeIcon, { ICON_NAMES } from "@/components/activities/type-icon";

export default function ActivityTypesPage() {
  const qc = useQueryClient();
  const types = useQuery<any>({ queryKey: ["activity-types", "all"], queryFn: () => api("/activity-types?include_inactive=true") });
  const canned = useQuery<any[]>({ queryKey: ["canned-notes"], queryFn: () => api("/canned-notes") });
  const [msg, setMsg] = useState("");
  const reload = () => { qc.invalidateQueries({ queryKey: ["activity-types"] }); qc.invalidateQueries({ queryKey: ["canned-notes"] }); };
  async function save(t: any, data: any) {
    try { await api(`/activity-types/${t.id}`, { method: "PATCH", json: { ...t, outcomes: t.outcomes.map((o: any) => o.value), ...data } }); reload(); setMsg("ذخیره شد"); }
    catch (e) { setMsg((e as ApiError).message); }
  }
  const [nt, setNt] = useState({ name: "", icon: "task", color: "#64748b" });
  const [nc, setNc] = useState({ title: "", body: "" });
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">انواع فعالیت و یادداشت‌های آماده</h1>
      {msg && <p role="status" className="text-sm text-brand">{msg}</p>}
      <Card>
        <table className="w-full text-sm">
          <thead className="text-xs text-stone-500"><tr className="text-right"><th className="p-1">آیکن</th><th className="p-1">نام</th><th className="p-1">مدت پیش‌فرض</th><th className="p-1">ارتباط با مشتری</th><th className="p-1">نمایش در فرم</th><th className="p-1">فعال</th></tr></thead>
          <tbody>
            {(types.data?.types ?? []).map((t: any) => (
              <tr key={t.id} className="border-t">
                <td className="p-1"><Select aria-label={`آیکن ${t.name}`} value={t.icon} onChange={(e) => save(t, { icon: e.target.value })}>{ICON_NAMES.map((i) => <option key={i} value={i}>{i}</option>)}</Select> <TypeIcon icon={t.icon} color={t.color} /></td>
                <td className="p-1"><Input defaultValue={t.name} aria-label="نام" onBlur={(e) => e.target.value !== t.name && save(t, { name: e.target.value })} /></td>
                <td className="p-1"><Input defaultValue={faDigits(t.default_duration_min)} aria-label="مدت" className="w-20" onBlur={(e) => save(t, { default_duration_min: Number(toAsciiDigits(e.target.value)) || 0 })} /></td>
                <td className="p-1"><input type="checkbox" aria-label="ارتباط با مشتری" checked={t.is_contact} onChange={(e) => save(t, { is_contact: e.target.checked })} /></td>
                <td className="p-1"><input type="checkbox" aria-label="نمایش در فرم" checked={t.show_in_form} onChange={(e) => save(t, { show_in_form: e.target.checked })} /></td>
                <td className="p-1"><input type="checkbox" aria-label="فعال" checked={t.active} onChange={(e) => save(t, { active: e.target.checked })} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-stone-500">«ارتباط با مشتری» یعنی انجام این فعالیت، پیگیری دوره‌ای شخص را از نو تنظیم می‌کند و معامله را از حالت فاسد خارج می‌کند.</p>
        <form className="mt-3 flex flex-wrap gap-2" onSubmit={async (e) => { e.preventDefault(); try { await api("/activity-types", { method: "POST", json: nt }); setNt({ name: "", icon: "task", color: "#64748b" }); reload(); } catch (er) { setMsg((er as ApiError).message); } }}>
          <Input value={nt.name} onChange={(e) => setNt({ ...nt, name: e.target.value })} placeholder="نوع جدید" aria-label="نام نوع جدید" className="w-48" />
          <Select value={nt.icon} onChange={(e) => setNt({ ...nt, icon: e.target.value })} aria-label="آیکن نوع جدید">{ICON_NAMES.map((i) => <option key={i}>{i}</option>)}</Select>
          <input type="color" value={nt.color} onChange={(e) => setNt({ ...nt, color: e.target.value })} aria-label="رنگ" />
          <Button type="submit">افزودن نوع</Button>
        </form>
      </Card>
      <Card>
        <h2 className="mb-2 font-bold">یادداشت‌های آماده</h2>
        <ul className="mb-3 space-y-1 text-sm">
          {(canned.data ?? []).map((c) => (
            <li key={c.id} className="flex items-center gap-2"><b>{c.title}:</b> <span className="flex-1 text-stone-600">{c.body}</span>
              <button aria-label={`حذف ${c.title}`} onClick={async () => { await api(`/canned-notes/${c.id}`, { method: "DELETE" }); reload(); }}><Trash2 size={14} /></button></li>
          ))}
        </ul>
        <form className="flex flex-wrap gap-2" onSubmit={async (e) => { e.preventDefault(); try { await api("/canned-notes", { method: "POST", json: nc }); setNc({ title: "", body: "" }); reload(); } catch (er) { setMsg((er as ApiError).message); } }}>
          <Input value={nc.title} onChange={(e) => setNc({ ...nc, title: e.target.value })} placeholder="عنوان" aria-label="عنوان یادداشت آماده" className="w-40" />
          <Input value={nc.body} onChange={(e) => setNc({ ...nc, body: e.target.value })} placeholder="متن" aria-label="متن یادداشت آماده" className="flex-1" />
          <Button type="submit">افزودن</Button>
        </form>
      </Card>
    </div>
  );
}
