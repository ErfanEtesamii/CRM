"use client";
// Goals (Didar «هدف‌گذاری»): every goal as a card with a progress ring, the expected-pace marker and per-person split;
// the hero says at a glance how many are on track. Create / edit in one modal; goals can be paused instead of deleted.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, CheckCircle2, Clock3, Pause, Pencil, Play, Plus, Target, Trash2, TrendingDown } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { useActivityTypes } from "@/lib/activities";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, Card, CardSkeleton, ConfirmDialog, Empty, Field, Glance, Input, JalaliDateInput, Modal, Num, Select, Switch, cn, useToast } from "@/components/ui";
import { shortMoney } from "@/components/pipelines/board-glance";

const KINDS: Record<string, string> = { deals_added: "معامله‌ی جدید", deals_advanced: "رسیدن به یک مرحله", deals_won: "معامله‌ی موفق", activities_done: "فعالیت انجام‌شده" };
const PERIOD: Record<string, string> = { monthly: "ماهانه", seasonal: "فصلی", yearly: "سالانه" };
const fmt = (g: any, v: number) => (g.unit === "amount" ? shortMoney(v) : faDigits(Math.round(v)));

function Ring({ ratio, behind }: { ratio: number; behind: boolean }) {
  const r = 30, c = 2 * Math.PI * r, v = Math.max(0, Math.min(1, ratio));
  return (
    <svg width="76" height="76" viewBox="0 0 76 76" className="shrink-0" aria-hidden>
      <circle cx="38" cy="38" r={r} fill="none" strokeWidth="8" className="stroke-[var(--ov-08)]" />
      <circle cx="38" cy="38" r={r} fill="none" strokeWidth="8" strokeLinecap="round" strokeDasharray={`${c * v} ${c}`} transform="rotate(-90 38 38)"
        style={{ stroke: v >= 1 ? "var(--green-deco)" : behind ? "var(--orange)" : "var(--accent)", transition: "stroke-dasharray .4s" }} />
      <text x="38" y="43" textAnchor="middle" className="fill-[var(--text)] text-[15px] font-extrabold">{faDigits(Math.round(v * 100))}٪</text>
    </svg>
  );
}

export default function Goals() {
  const qc = useQueryClient(); const toast = useToast();
  const [paused, setPaused] = useState(false);
  const q = useQuery<any[]>({ queryKey: ["goals", paused], queryFn: () => api(`/analytics/goals?active=${!paused}`) });
  const users = useUsers();
  const teams = useQuery<any[]>({ queryKey: ["teams"], queryFn: () => api("/teams") });
  const [edit, setEdit] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const inv = () => qc.invalidateQueries({ queryKey: ["goals"] });
  const remove = useMutation({ mutationFn: (id: string) => api(`/analytics/goals/${id}`, { method: "DELETE" }), onSuccess: () => { setDel(null); toast.success("هدف حذف شد"); inv(); } });
  const toggle = useMutation({ mutationFn: (g: any) => api(`/analytics/goals/${g.id}`, { method: "PUT", json: { name: g.name, kind: g.kind, unit: g.unit, period: g.period, ...g.config, active: !g.config.active } }), onSuccess: () => { toast.success("هدف به‌روز شد"); inv(); } });
  const rows = q.data ?? [];
  const done = rows.filter((g) => g.ratio >= 1).length, behind = rows.filter((g) => g.behind && g.ratio < 1).length;
  const avg = rows.length ? rows.reduce((a, g) => a + Math.min(1, g.ratio ?? 0), 0) / rows.length : 0;
  const scopeName = (g: any) => g.config.scope === "user" ? users.data?.find((u: any) => u.id === g.config.scope_id)?.full_name : g.config.scope === "team" ? teams.data?.find((t: any) => t.id === g.config.scope_id)?.name : "همه";
  const uname = (id: string) => users.data?.find((u: any) => u.id === id)?.full_name ?? "؟";
  return (
    <div className="space-y-4">
      <Glance title="اهداف" icon={Award} description="هدف فروش و فعالیت برای همه، یک تیم یا یک نفر؛ خط عمودی جایی است که امروز باید باشید."
        actions={<><Button variant={paused ? "primary" : "outline"} onClick={() => setPaused(!paused)}>{paused ? "اهداف فعال" : "متوقف‌شده‌ها"}</Button><Button onClick={() => setEdit({ name: "", kind: "deals_won", unit: "count", period: "monthly", pipeline_id: "", stage_id: "", activity_type_ids: [], scope: "all", scope_id: "", recurring: true, start_date: new Date().toISOString().slice(0, 10), target: "", active: true })}><Plus size={16} aria-hidden /> هدف جدید</Button></>}
        groups={rows.length ? [{ tiles: [
          { label: paused ? "متوقف" : "هدف فعال", value: <Num>{faDigits(rows.length)}</Num>, icon: Target, tone: "brand" },
          { label: "میانگین پیشرفت", value: <Num>{`${faDigits(Math.round(avg * 100))}٪`}</Num>, icon: Clock3, tone: "info" },
          { label: "عقب از برنامه", value: <Num>{faDigits(behind)}</Num>, icon: TrendingDown, tone: "warning", zero: !behind },
          { label: "رسیده", value: <Num>{faDigits(done)}</Num>, icon: CheckCircle2, tone: "success", zero: !done },
        ] }] : []} />
      {q.isLoading ? <CardSkeleton n={3} /> : !rows.length ? (
        <Card tone="flat"><Empty icon={<Target size={22} />} title={paused ? "هدف متوقف‌شده‌ای نیست" : "هنوز هدفی تعریف نشده"} hint="مثلاً «۳۰ معامله‌ی موفق در ماه برای تیم فروش» یا «۲۰۰ تماس انجام‌شده»؛ پیشرفت هر روز خودکار حساب می‌شود." /></Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((g) => (
            <section key={g.id} className={cn("space-y-3 rounded-2xl border bg-card p-4 shadow-sm", g.ratio >= 1 ? "border-success-solid" : g.behind ? "border-warning" : "border-line")}>
              <div className="flex items-start gap-3">
                <Ring ratio={g.ratio ?? 0} behind={g.behind} />
                <div className="min-w-0 flex-1 space-y-1">
                  <h3 className="font-extrabold leading-6">{g.name}</h3>
                  <div className="flex flex-wrap gap-1 text-[11px]"><Badge tone="brand">{KINDS[g.kind]}</Badge><Badge>{PERIOD[g.period]}</Badge><Badge tone="info">{scopeName(g) ?? "…"}</Badge></div>
                  <div className="num text-lg font-extrabold">{fmt(g, g.achieved)} <span className="text-sm font-medium text-hint">از {fmt(g, g.target)}</span></div>
                </div>
              </div>
              <div className="relative h-2.5 rounded-full bg-ov8" title={`مورد انتظار تا امروز: ${fmt(g, g.expected)}`}>
                <div className={cn("h-full rounded-full", g.ratio >= 1 ? "bg-success-solid" : g.behind ? "bg-warning" : "bg-accent")} style={{ width: `${Math.min(100, (g.ratio ?? 0) * 100)}%` }} />
                <i className="absolute -top-1 h-[18px] w-0.5 rounded bg-text" style={{ insetInlineStart: `${Math.min(100, g.elapsed_share * 100)}%` }} aria-hidden />
              </div>
              <div className="flex items-center justify-between text-[11px] text-hint">
                <span><Num>{jDate(g.start)}</Num> تا <Num>{jDate(g.end)}</Num></span>
                {g.ratio >= 1 ? <Badge tone="success">رسید 🎯</Badge> : g.behind ? <Badge tone="warning">عقب‌تر از برنامه</Badge> : <Badge tone="success">طبق برنامه</Badge>}
              </div>
              {g.per_user?.length > 0 && <ul className="space-y-1 rounded-xl bg-ov p-2 text-xs">{g.per_user.map((p: any) => (
                <li key={p.user_id} className="flex items-center gap-2"><span className="w-24 truncate">{uname(p.user_id)}</span>
                  <span className="h-1.5 flex-1 rounded-full bg-card"><span className="block h-full rounded-full bg-accent" style={{ width: `${Math.min(100, (p.ratio ?? 0) * 100)}%` }} /></span>
                  <Num className="w-16 text-left">{`${fmt(g, p.achieved)}/${fmt(g, p.target)}`}</Num></li>))}</ul>}
              <div className="flex gap-1 border-t border-line pt-2">
                <Button size="sm" variant="ghost" onClick={() => setEdit({ id: g.id, name: g.name, kind: g.kind, unit: g.unit, period: g.period, ...g.config, pipeline_id: g.config.pipeline_id ?? "", stage_id: g.config.stage_id ?? "", scope_id: g.config.scope_id ?? "", target: String(g.config.target) })}><Pencil size={14} aria-hidden /> ویرایش</Button>
                <Button size="sm" variant="ghost" onClick={() => toggle.mutate(g)}>{g.config.active ? <><Pause size={14} aria-hidden /> توقف</> : <><Play size={14} aria-hidden /> فعال</>}</Button>
                <span className="flex-1" />
                <Button size="sm" variant="ghost" aria-label="حذف" onClick={() => setDel(g)}><Trash2 size={14} aria-hidden /></Button>
              </div>
            </section>
          ))}
        </div>
      )}
      {edit && <GoalEditor value={edit} onClose={() => setEdit(null)} teams={teams.data ?? []} />}
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} danger confirmLabel="حذف" busy={remove.isPending} title="حذف هدف؟" message={del ? `«${del.name}» حذف می‌شود. اگر فقط موقتاً نمی‌خواهید، «توقف» بزنید.` : ""} onConfirm={() => remove.mutate(del.id)} />
    </div>
  );
}

function GoalEditor({ value, onClose, teams }: { value: any; onClose: () => void; teams: any[] }) {
  const qc = useQueryClient(); const toast = useToast();
  const [v, setV] = useState<any>(value);
  const [err, setErr] = useState<string | null>(null);
  const set = (k: string, x: any) => setV((o: any) => ({ ...o, [k]: x }));
  const pipes = useQuery<any>({ queryKey: ["pipelines", "deal"], queryFn: () => api("/pipelines?kind=deal") });
  const users = useUsers();
  const types = useActivityTypes();
  const stages = (pipes.data?.items ?? []).find((p: any) => p.id === v.pipeline_id)?.stages ?? [];
  const save = useMutation({
    mutationFn: () => {
      const body = { name: v.name, kind: v.kind, unit: v.kind === "activities_done" ? "count" : v.unit, period: v.period, pipeline_id: v.pipeline_id || null, stage_id: v.stage_id || null,
        activity_type_ids: v.kind === "activities_done" ? v.activity_type_ids : [], scope: v.scope, scope_id: v.scope === "all" ? null : v.scope_id || null,
        recurring: v.recurring, start_date: v.start_date, target: Number(String(v.target).replace(/[^\d]/g, "")) || 0, active: v.active };
      return v.id ? api(`/analytics/goals/${v.id}`, { method: "PUT", json: body }) : api("/analytics/goals", { method: "POST", json: body });
    },
    onSuccess: () => { toast.success("هدف ذخیره شد"); qc.invalidateQueries({ queryKey: ["goals"] }); onClose(); },
    onError: (e: any) => setErr(e.message),
  });
  return (
    <Modal open onClose={onClose} title={v.id ? "ویرایش هدف" : "هدف جدید"} size="lg">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="نام هدف" className="sm:col-span-2">{(p) => <Input {...p} value={v.name} onChange={(e) => set("name", e.target.value)} placeholder="فروش ماهانه‌ی تیم سازمانی" />}</Field>
        <div className="sm:col-span-2"><div className="mb-1 text-sm font-medium text-hint">هدف روی</div>
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">{Object.entries(KINDS).map(([k, l]) => (
            <button key={k} type="button" aria-pressed={v.kind === k} onClick={() => set("kind", k)} className={cn("rounded-xl border-2 px-2 py-2 text-sm font-bold transition", v.kind === k ? "border-accent bg-brand-soft" : "border-line hover:border-accent")}>{l}</button>))}</div></div>
        {v.kind !== "activities_done" ? <>
          <Field label="کاریز">{(p) => <Select {...p} className="w-full" value={v.pipeline_id} onChange={(e) => setV({ ...v, pipeline_id: e.target.value, stage_id: "" })}><option value="">همه‌ی کاریزها</option>{(pipes.data?.items ?? []).map((x: any) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>}</Field>
          {v.kind === "deals_advanced" ? <Field label="مرحله">{(p) => <Select {...p} className="w-full" value={v.stage_id} onChange={(e) => set("stage_id", e.target.value)}><option value="">انتخاب کنید…</option>{stages.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>}</Field>
            : <Field label="بر اساس">{(p) => <Select {...p} className="w-full" value={v.unit} onChange={(e) => set("unit", e.target.value)}><option value="count">تعداد</option><option value="amount">مبلغ (ریال)</option></Select>}</Field>}
        </> : <div className="sm:col-span-2"><div className="mb-1 text-sm font-medium text-hint">نوع فعالیت (خالی = همه)</div>
          <div className="flex flex-wrap gap-1.5">{(types.data?.types ?? []).map((t: any) => { const on = v.activity_type_ids.includes(t.id); return (
            <button key={t.id} type="button" aria-pressed={on} onClick={() => set("activity_type_ids", on ? v.activity_type_ids.filter((x: string) => x !== t.id) : [...v.activity_type_ids, t.id])}
              className={cn("rounded-full border px-3 py-1 text-xs", on ? "border-accent bg-accent text-on-accent" : "border-line text-hint")}>{t.name}</button>); })}</div></div>}
        <Field label="برای">{(p) => <Select {...p} className="w-full" value={v.scope} onChange={(e) => setV({ ...v, scope: e.target.value, scope_id: "" })}><option value="all">همه</option><option value="team">یک تیم</option><option value="user">یک نفر</option></Select>}</Field>
        {v.scope !== "all" ? <Field label={v.scope === "team" ? "تیم" : "همکار"}>{(p) => <Select {...p} className="w-full" value={v.scope_id} onChange={(e) => set("scope_id", e.target.value)}><option value="">انتخاب کنید…</option>{(v.scope === "team" ? teams.map((t) => ({ id: t.id, name: t.name })) : (users.data ?? []).filter((u: any) => !u.deleted_at || u.id === v.scope_id).map((u: any) => ({ id: u.id, name: u.full_name }))).map((x: any) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>}</Field> : <span />}
        <Field label="دوره">{(p) => <Select {...p} className="w-full" value={v.period} onChange={(e) => set("period", e.target.value)}>{Object.entries(PERIOD).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}</Field>
        <Field label="شروع">{() => <JalaliDateInput ariaLabel="تاریخ شروع" value={v.start_date} onChange={(x) => set("start_date", x)} />}</Field>
        <Field label={v.unit === "amount" && v.kind !== "activities_done" ? "مقدار هدف (ریال)" : "مقدار هدف"}>{(p) => <Input {...p} dir="ltr" inputMode="numeric" value={v.target} onChange={(e) => set("target", e.target.value)} />}</Field>
        <div className="flex items-end gap-6 pb-2 text-sm"><label className="flex items-center gap-2"><Switch checked={v.recurring} onChange={(x) => set("recurring", x)} label="تکرار" /> تکرار در هر دوره</label></div>
      </div>
      {err && <p role="alert" className="mt-3 text-sm text-danger">{err}</p>}
      <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button loading={save.isPending} disabled={!v.name || !v.target} onClick={() => save.mutate()}>ذخیره</Button></div>
    </Modal>
  );
}
