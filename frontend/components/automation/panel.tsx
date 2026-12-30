"use client";
// Automation (SPEC 9): CRM rules (builder, dry-run test, run log) and cadences, each a tab of the «اتوماسیون» hub.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, Input, Label, Num, Select } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { SegTabs } from "@/components/ui/seg-tabs";
import { History, Workflow, type LucideIcon } from "lucide-react";

const ICONS: Record<string, LucideIcon> = { rules: Workflow, runs: History };
const TABS = [["rules", "قوانین"], ["runs", "گزارش اجرا"]] as const;
const TONE: Record<string, "stone" | "green" | "red" | "amber" | "brand"> = {
  done: "green", failed: "red", waiting: "amber", running: "brand", queued: "amber", skipped: "stone", cancelled: "stone",
};
const pretty = (v: unknown) => JSON.stringify(v, null, 2);

export default function AutomationPanel({ section }: { section: "rules" | "cadences" }) {
  const [tab, setTab] = useState<string>("rules");
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const ok = (text: string) => setMsg({ tone: "ok", text });
  const bad = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" });
  return (
    <div className="space-y-4">
      <PageHeader title={section === "rules" ? "اتوماسیون CRM" : "کادنس‌ها"} description={section === "rules" ? "قوانین «اگر این اتفاق افتاد، آن کار را انجام بده» و گزارش اجرای آن‌ها." : "برنامه‌های پیگیری مرحله‌های کاریز."} />
      {section === "rules" && <SegTabs value={tab} onChange={(k) => { setTab(k); setMsg(null); }} items={TABS.map(([k, l]) => ({ key: k, label: l, icon: ICONS[k] }))} />}
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={`rounded-xl px-4 py-3 text-sm ${msg.tone === "err" ? "bg-danger-soft text-danger" : "bg-success-soft text-success"}`}>{msg.text}</p>}
      {section === "rules" && tab === "rules" && <Rules ok={ok} bad={bad} />}
      {section === "rules" && tab === "runs" && <Runs ok={ok} bad={bad} />}
      {section === "cadences" && <Cadences ok={ok} bad={bad} />}
    </div>
  );
}
type P = { ok: (t: string) => void; bad: (e: unknown) => void };

function Rules({ ok, bad }: P) {
  const qc = useQueryClient();
  const rules = useQuery<any[]>({ queryKey: ["auto-rules"], queryFn: () => api("/automation/rules") });
  const meta = useQuery<any>({ queryKey: ["auto-meta"], queryFn: () => api("/automation/meta"), staleTime: 60_000 });
  const [edit, setEdit] = useState<any | null>(null);
  const [testId, setTestId] = useState("");
  const [result, setResult] = useState<any>(null);
  const inv = () => qc.invalidateQueries({ queryKey: ["auto-rules"] });
  const blank = { name: "", trigger: { type: "item_created", entity: "deal" }, conditions: null, actions: [], active: true };

  async function save() {
    try {
      const body = { ...edit, trigger: JSON.parse(edit._trigger ?? pretty(edit.trigger)), actions: JSON.parse(edit._actions ?? pretty(edit.actions)),
        conditions: (edit._cond ?? "").trim() ? JSON.parse(edit._cond) : edit._cond === undefined ? edit.conditions : null };
      for (const k of ["_trigger", "_actions", "_cond", "summary", "id", "last_run"]) delete body[k];
      await api(edit.id ? `/automation/rules/${edit.id}` : "/automation/rules", { method: edit.id ? "PUT" : "POST", json: body });
      setEdit(null); inv(); ok("قانون ذخیره شد");
    } catch (e) { bad(e instanceof SyntaxError ? new ApiError(0, "JSON نامعتبر است") : e); }
  }
  async function test() {
    try {
      const rule = { ...edit, trigger: JSON.parse(edit._trigger ?? pretty(edit.trigger)), actions: JSON.parse(edit._actions ?? pretty(edit.actions)),
        conditions: (edit._cond ?? "").trim() ? JSON.parse(edit._cond) : null, name: edit.name || "آزمایش" };
      for (const k of ["_trigger", "_actions", "_cond", "summary", "id", "last_run"]) delete rule[k];
      setResult(await api("/automation/rules/test", { method: "POST", json: { rule, entity: rule.trigger.entity ?? "deal", entity_id: testId.trim() } }));
    } catch (e) { bad(e instanceof SyntaxError ? new ApiError(0, "JSON نامعتبر است") : e); }
  }
  async function toggle(r: any) { try { await api(`/automation/rules/${r.id}/toggle`, { method: "POST" }); inv(); } catch (e) { bad(e); } }
  async function del(r: any) { if (!confirm(`حذف «${r.name}»؟`)) return; try { await api(`/automation/rules/${r.id}`, { method: "DELETE" }); inv(); } catch (e) { bad(e); } }

  if (edit) return (
    <div className="space-y-3 rounded-2xl border border-line bg-card p-5 shadow-sm">
      <div><Label>نام قانون</Label><Input aria-label="نام قانون" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></div>
      <div className="text-xs text-hint">محرک‌ها: {(meta.data?.triggers ?? []).map((t: any) => `${t.type} (${t.label})`).join("، ")}</div>
      <div><Label>محرک (JSON)</Label><textarea dir="ltr" aria-label="محرک" className="h-24 w-full rounded-xl border border-line bg-field p-3 font-mono text-xs"
        value={edit._trigger ?? pretty(edit.trigger)} onChange={(e) => setEdit({ ...edit, _trigger: e.target.value })} /></div>
      <div><Label>شرط‌ها (JSON، اختیاری — همان ساختار فیلتر)</Label><textarea dir="ltr" aria-label="شرط‌ها" className="h-20 w-full rounded-xl border border-line bg-field p-3 font-mono text-xs"
        value={edit._cond ?? (edit.conditions ? pretty(edit.conditions) : "")} onChange={(e) => setEdit({ ...edit, _cond: e.target.value })} /></div>
      <div className="text-xs text-hint">اقدام‌ها: {(meta.data?.actions ?? []).map((a: any) => `${a.type} (${a.label})`).join("، ")}</div>
      <div><Label>اقدام‌ها (JSON، به ترتیب اجرا)</Label><textarea dir="ltr" aria-label="اقدام‌ها" className="h-40 w-full rounded-xl border border-line bg-field p-3 font-mono text-xs"
        value={edit._actions ?? pretty(edit.actions)} onChange={(e) => setEdit({ ...edit, _actions: e.target.value })} /></div>
      <div className="flex flex-wrap items-end gap-2">
        <Button onClick={save} disabled={!edit.name.trim()}>ذخیره</Button>
        <Button variant="ghost" onClick={() => { setEdit(null); setResult(null); }}>انصراف</Button>
        <span className="mx-2 text-hint">|</span>
        <Input dir="ltr" className="w-72" aria-label="شناسه رکورد آزمایشی" placeholder="شناسه معامله/کارت برای آزمایش" value={testId} onChange={(e) => setTestId(e.target.value)} />
        <Button variant="ghost" onClick={test} disabled={!testId.trim()}>آزمایش (بدون اثر واقعی)</Button>
      </div>
      {result && <div className="rounded-xl bg-ov p-4 text-sm">
        <p>شرط‌ها: {result.conditions_match ? "برقرار" : "برقرار نیست"}</p>
        <ol className="list-decimal pr-5">{(result.steps ?? []).map((s: any, i: number) => <li key={i}>{s.label ?? s.type}: {typeof s.detail === "string" ? s.detail : pretty(s.detail)}</li>)}</ol>
      </div>}
    </div>
  );
  return (
    <div className="space-y-3">
      <Button onClick={() => setEdit({ ...blank })}>قانون جدید</Button>
      {(rules.data ?? []).map((r) => (
        <div key={r.id} className="relative flex flex-wrap items-center gap-3 overflow-hidden rounded-2xl border border-line bg-card p-4 shadow-sm transition hover:shadow-md"><span className="absolute inset-y-0 right-0 w-1.5" style={{ background: r.active ? "var(--accent)" : "var(--hint)" }} aria-hidden />
          <div className="min-w-0 flex-1"><div className="font-bold">{r.name}</div><div className="text-xs text-hint">{r.summary}</div></div>
          {r.last_run && <Badge tone={TONE[r.last_run.status] ?? "stone"}>{r.last_run.status}</Badge>}
          <Badge tone={r.active ? "green" : "stone"}>{r.active ? "فعال" : "غیرفعال"}</Badge>
          <Button variant="ghost" onClick={() => toggle(r)}>{r.active ? "غیرفعال" : "فعال"}</Button>
          <Button variant="ghost" onClick={() => setEdit({ ...r })}>ویرایش</Button>
          <Button variant="ghost" onClick={() => del(r)}>حذف</Button>
        </div>))}
      {rules.data?.length === 0 && <p className="rounded-2xl border border-dashed border-line p-8 text-center text-sm text-hint">هنوز قانونی نساخته‌اید؛ با «قانون جدید» شروع کنید.</p>}
    </div>
  );
}

function Runs({ ok, bad }: P) {
  const qc = useQueryClient();
  const [status, setStatus] = useState("");
  const runs = useQuery<any>({ queryKey: ["auto-runs", status], queryFn: () => api(`/automation/runs${status ? `?status=${status}` : ""}`), refetchInterval: 15_000 });
  async function act(id: string, what: "retry" | "cancel") { try { await api(`/automation/runs/${id}/${what}`, { method: "POST" }); qc.invalidateQueries({ queryKey: ["auto-runs"] }); ok("انجام شد"); } catch (e) { bad(e); } }
  return (
    <div className="space-y-3">
      <Select aria-label="وضعیت" value={status} onChange={(e) => setStatus(e.target.value)}>
        <option value="">همه وضعیت‌ها</option>
        {["queued", "running", "waiting", "done", "failed", "skipped", "cancelled"].map((s) => <option key={s} value={s}>{s}</option>)}
      </Select>
      {(runs.data?.items ?? []).map((r: any) => (
        <details key={r.id} className="rounded-2xl border border-line bg-card p-4 shadow-sm">
          <summary className="flex cursor-pointer flex-wrap items-center gap-3">
            <span className="font-bold">{r.rule_name}</span><Badge tone={TONE[r.status] ?? "stone"}>{r.status}</Badge>
            <span className="text-xs text-hint">گام <Num>{r.current_step}/{r.steps}</Num><span className="mx-1">|</span>{new Date(r.started_at).toLocaleString("fa-IR")}</span>
            {r.status === "failed" && <Button variant="ghost" onClick={(e) => { e.preventDefault(); act(r.id, "retry"); }}>تلاش دوباره</Button>}
            {r.status === "waiting" && <Button variant="ghost" onClick={(e) => { e.preventDefault(); act(r.id, "cancel"); }}>لغو</Button>}
          </summary>
          <pre dir="ltr" className="mt-2 overflow-auto rounded-xl bg-ov p-3 text-xs">{pretty(r.log)}</pre>
        </details>))}
      {runs.data?.items?.length === 0 && <p className="rounded-2xl border border-dashed border-line p-8 text-center text-sm text-hint">اجرایی ثبت نشده است.</p>}
    </div>
  );
}

function Cadences({ ok, bad }: P) {
  const qc = useQueryClient();
  const list = useQuery<any[]>({ queryKey: ["cadences"], queryFn: () => api("/cadences") });
  const [edit, setEdit] = useState<any | null>(null);
  async function save() {
    try {
      const body = { name: edit.name, on_stage_exit: edit.on_stage_exit ?? "cancel_open", active: edit.active ?? true, steps: JSON.parse(edit._steps ?? pretty(edit.steps)) };
      await api(edit.id ? `/cadences/${edit.id}` : "/cadences", { method: edit.id ? "PUT" : "POST", json: body });
      setEdit(null); qc.invalidateQueries({ queryKey: ["cadences"] }); ok("کادنس ذخیره شد");
    } catch (e) { bad(e instanceof SyntaxError ? new ApiError(0, "JSON نامعتبر است") : e); }
  }
  async function del(c: any) { if (!confirm(`حذف «${c.name}»؟`)) return; try { await api(`/cadences/${c.id}`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["cadences"] }); } catch (e) { bad(e); } }
  if (edit) return (
    <div className="space-y-3 rounded-2xl border border-line bg-card p-5 shadow-sm">
      <div><Label>نام</Label><Input aria-label="نام کادنس" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></div>
      <div><Label>هنگام خروج از مرحله</Label><Select aria-label="خروج از مرحله" value={edit.on_stage_exit ?? "cancel_open"} onChange={(e) => setEdit({ ...edit, on_stage_exit: e.target.value })}>
        <option value="cancel_open">لغو فعالیت‌های باز</option><option value="keep">نگه‌داشتن</option></Select></div>
      <div><Label>گام‌ها (JSON)</Label><textarea dir="ltr" aria-label="گام‌ها" className="h-56 w-full rounded-xl border border-line bg-field p-3 font-mono text-xs"
        value={edit._steps ?? pretty(edit.steps)} onChange={(e) => setEdit({ ...edit, _steps: e.target.value })} /></div>
      <div className="flex gap-2"><Button onClick={save} disabled={!edit.name.trim()}>ذخیره</Button><Button variant="ghost" onClick={() => setEdit(null)}>انصراف</Button></div>
    </div>
  );
  return (
    <div className="space-y-3">
      <Button onClick={() => setEdit({ name: "", steps: [] })}>کادنس جدید</Button>
      {(list.data ?? []).map((c) => (
        <div key={c.id} className="flex items-center gap-3 rounded-2xl border border-line bg-card p-4 shadow-sm">
          <div className="flex-1 font-bold">{c.name} <span className="text-xs font-normal text-hint">({(c.steps ?? []).length} گام)</span></div>
          <Button variant="ghost" onClick={() => setEdit({ ...c })}>ویرایش</Button><Button variant="ghost" onClick={() => del(c)}>حذف</Button>
        </div>))}
    </div>
  );
}
