"use client";
// Automation → Auto-assignment (SPEC 9.5): ordered rules, method, caps, fallback, preview of the next picks, log.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Eye, History, Pencil, Plus, Trash2, Users2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Button, Card, Empty, Field, Input, Select, Switch, Textarea } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const METHODS: Record<string, string> = { round_robin: "نوبتی", weighted: "وزنی", least_open: "کمترین باز" };
const APPLIES: Record<string, string> = { created: "هنگام ایجاد", pipeline_entered: "ورود به قیف", stage_entered: "ورود به مرحله" };

export default function AssignmentSettings() {
  const qc = useQueryClient();
  const rules = useQuery<any[]>({ queryKey: ["assign-rules"], queryFn: () => api("/assignment/rules") });
  const log = useQuery<any>({ queryKey: ["assign-log"], queryFn: () => api("/assignment/log") });
  const teams = useQuery<any>({ queryKey: ["teams-list"], queryFn: () => api("/teams") });
  const [edit, setEdit] = useState<any | null>(null);
  const [prev, setPrev] = useState<Record<string, any[]>>({});
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const bad = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : e instanceof SyntaxError ? "JSON شرط‌ها نامعتبر است" : "خطا" });
  const inv = () => qc.invalidateQueries({ queryKey: ["assign-rules"] });
  const teamList: any[] = Array.isArray(teams.data) ? teams.data : teams.data?.items ?? [];

  async function save() {
    try {
      const body = { name: edit.name, order: Number(edit.order) || 0, active: edit.active ?? true, entity: edit.entity ?? "deal", applies_on: edit.applies_on ?? "created",
        conditions: (edit._cond ?? "").trim() ? JSON.parse(edit._cond) : edit._cond === undefined ? edit.conditions ?? null : null,
        target_type: "team", target_id: edit.target_id, method: edit.method ?? "round_robin", respect_attendance: !!edit.respect_attendance,
        max_open_per_user: edit.max_open_per_user ? Number(edit.max_open_per_user) : null, fallback_user_id: edit.fallback_user_id || null };
      await api(edit.id ? `/assignment/rules/${edit.id}` : "/assignment/rules", { method: edit.id ? "PUT" : "POST", json: body });
      setEdit(null); inv(); setMsg({ tone: "ok", text: "ذخیره شد" });
    } catch (e) { bad(e); }
  }
  async function del(r: any) { if (!confirm(`حذف «${r.name}»؟`)) return; try { await api(`/assignment/rules/${r.id}`, { method: "DELETE" }); inv(); } catch (e) { bad(e); } }
  async function preview(r: any) { try { setPrev({ ...prev, [r.id]: await api(`/assignment/rules/${r.id}/preview`) }); } catch (e) { bad(e); } }
  async function move(i: number, d: number) {
    const ids = (rules.data ?? []).map((r) => r.id); const j = i + d; if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    try { await api("/assignment/rules/reorder", { method: "POST", json: { ids } }); inv(); } catch (e) { bad(e); }
  }
  const list = rules.data ?? [];
  const logItems: any[] = (log.data?.items ?? log.data ?? []).slice(0, 20);
  return (
    <div className="space-y-6">
      <PageHeader title="تخصیص خودکار" description="قوانین به ترتیب بررسی می‌شوند؛ اولین قانونی که شرطش برقرار باشد مالک معامله را تعیین می‌کند."
        actions={!edit && <Button onClick={() => setEdit({ name: "", method: "round_robin", applies_on: "created" })}><Plus size={16} aria-hidden /> قانون جدید</Button>} />
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={`rounded-lg px-4 py-3 text-sm ${msg.tone === "err" ? "bg-danger-soft text-danger" : "bg-success-soft text-success"}`}>{msg.text}</p>}

      {edit && (
        <Card title={edit.id ? "ویرایش قانون" : "قانون جدید"} tone="raised">
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="نام قانون">{(a) => <Input {...a} value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />}</Field>
            <Field label="تیم مقصد">{(a) => <Select {...a} className="w-full" value={edit.target_id ?? ""} onChange={(e) => setEdit({ ...edit, target_id: e.target.value })}><option value="">انتخاب تیم…</option>{teamList.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select>}</Field>
            <Field label="روش تخصیص" hint="نوبتی: به‌ترتیب. وزنی: بر اساس وزن عضو در تیم. کمترین باز: به کسی که کمترین معامله‌ی باز دارد.">{(a) => <Select {...a} className="w-full" value={edit.method ?? "round_robin"} onChange={(e) => setEdit({ ...edit, method: e.target.value })}>{Object.entries(METHODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>}</Field>
            <Field label="زمان اجرا">{(a) => <Select {...a} className="w-full" value={edit.applies_on ?? "created"} onChange={(e) => setEdit({ ...edit, applies_on: e.target.value })}>{Object.entries(APPLIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>}</Field>
            <Field label="سقف معاملات باز برای هر نفر" hint="خالی یعنی بدون سقف.">{(a) => <Input {...a} dir="ltr" value={edit.max_open_per_user ?? ""} onChange={(e) => setEdit({ ...edit, max_open_per_user: e.target.value })} />}</Field>
            <div className="flex items-center gap-3 self-end rounded-xl bg-ov p-3 text-sm"><Switch label="فقط افراد حاضر" checked={!!edit.respect_attendance} onChange={(v) => setEdit({ ...edit, respect_attendance: v })} />فقط افراد حاضر (سیستم حضور و غیاب)</div>
            <div className="md:col-span-2"><Field label="شرط‌ها (JSON، اختیاری)" hint="اگر خالی باشد، قانون برای همه‌ی موارد اجرا می‌شود.">{(a) => <Textarea {...a} dir="ltr" rows={4} className="font-mono text-xs"
              value={edit._cond ?? (edit.conditions ? JSON.stringify(edit.conditions, null, 2) : "")} onChange={(e) => setEdit({ ...edit, _cond: e.target.value })} />}</Field></div>
          </div>
          <div className="mt-4 flex gap-2"><Button onClick={save} disabled={!edit.name.trim() || !edit.target_id}>ذخیره</Button><Button variant="ghost" onClick={() => setEdit(null)}>انصراف</Button></div>
        </Card>
      )}

      {list.length === 0 && !edit ? <Card tone="flat"><Empty icon={<Users2 size={22} />} title="هنوز قانونی ندارید" hint="با یک قانون ساده شروع کنید: معاملات جدید به‌صورت نوبتی بین اعضای یک تیم پخش شوند." /></Card> : (
        <ol className="space-y-3">
          {list.map((r, i) => (
            <li key={r.id} className="relative overflow-hidden rounded-2xl border border-line bg-card p-4 shadow-sm transition hover:shadow-md">
              <span className="absolute inset-y-0 right-0 w-1.5" style={{ background: r.active ? "var(--accent)" : "var(--hint)" }} aria-hidden />
              <div className="flex flex-wrap items-center gap-3">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-soft text-sm font-black text-brand">{faDigits(i + 1)}</span>
                <div className="min-w-0 flex-1"><div className="truncate font-extrabold">{r.name}</div>
                  <div className="mt-1 flex flex-wrap gap-1.5"><Badge tone="brand">{METHODS[r.method]}</Badge><Badge tone="info">{APPLIES[r.applies_on]}</Badge><Badge tone={r.active ? "success" : "neutral"} dot>{r.active ? "فعال" : "غیرفعال"}</Badge></div></div>
                <div className="flex flex-wrap items-center gap-1">
                  <Button variant="ghost" size="sm" aria-label="بالا" disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp size={15} /></Button>
                  <Button variant="ghost" size="sm" aria-label="پایین" disabled={i === list.length - 1} onClick={() => move(i, 1)}><ArrowDown size={15} /></Button>
                  <Button variant="outline" size="sm" onClick={() => preview(r)}><Eye size={14} aria-hidden /> پیش‌نمایش</Button>
                  <Button variant="outline" size="sm" onClick={() => setEdit({ ...r })}><Pencil size={14} aria-hidden /> ویرایش</Button>
                  <Button variant="ghost" size="sm" className="text-danger" aria-label="حذف" onClick={() => del(r)}><Trash2 size={15} /></Button>
                </div>
              </div>
              {prev[r.id] && <p className="mt-3 rounded-lg bg-ov px-3 py-2 text-xs text-hint">نفرات بعدی: <b className="text-text">{prev[r.id].map((p: any) => p.name ?? p.user_id).join("  ←  ")}</b></p>}
            </li>))}
        </ol>)}

      <Card title={<span className="flex items-center gap-2"><History size={16} aria-hidden /> آخرین تخصیص‌ها</span>}>
        {logItems.length === 0 ? <p className="text-sm text-hint">هنوز تخصیصی انجام نشده.</p> : (
          <ul className="divide-y divide-line text-sm">{logItems.map((l: any) => (
            <li key={l.id} className="flex flex-wrap items-center gap-2 py-2.5"><span className="font-medium">{l.item_title ?? l.item_id}</span><span className="text-hint">←</span><b className="text-brand">{l.user_name ?? l.user_id}</b><Badge>{l.reason ?? l.method}</Badge></li>))}</ul>)}
      </Card>
    </div>
  );
}
