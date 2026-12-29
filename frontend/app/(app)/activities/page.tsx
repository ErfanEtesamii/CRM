"use client";
// Activities page (SPEC 5.2.2): list and calendar, time tabs with counts, type chips, owner / status / scope
// filters, advanced filter, inline done checkbox, bulk reschedule / reassign / done.
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CalendarCheck, CalendarClock, CalendarDays, CalendarRange, List, ListChecks, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { isoToJ, todayIso, useActivityTypes, type Activity } from "@/lib/activities";
import { useUsers } from "@/lib/pipelines";
import { Avatar, Button, Card, cn, Empty, Glance, Num, Select, ListSkeleton , Panel } from "@/components/ui";
import FilterBuilder from "@/components/filter-builder";
import { useActivityUI } from "@/components/activities/activity-ui";
import CalendarView from "@/components/activities/calendar-view";
import TypeIcon from "@/components/activities/type-icon";
import { DateField } from "@/components/activities/activity-form";

const TABS: [string, string][] = [["past_to_today", "گذشته تا امروز"], ["overdue", "تاریخ گذشته"], ["today", "امروز"], ["tomorrow", "فردا"], ["week", "تا آخر هفته"], ["later", "تاریخ دیگر"], ["all", "همه"]];

export default function ActivitiesPage() {
  return <Suspense><Activities /></Suspense>;
}

function Activities() {
  const params = useSearchParams();
  const ui = useActivityUI();
  const types = useActivityTypes();
  const users = useUsers();
  const [view, setView] = useState<"list" | "calendar">("list");
  const [tab, setTab] = useState("past_to_today");
  const [typeIds, setTypeIds] = useState<string[]>([]);
  const [owner, setOwner] = useState("");
  const [status, setStatus] = useState("open");
  const [scope, setScope] = useState("all");
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState<any>({ op: "and", items: [] });
  const [adv, setAdv] = useState(false);
  const [sel, setSel] = useState<string[]>([]);
  const [bulkDate, setBulkDate] = useState(todayIso());
  const [bulkOwner, setBulkOwner] = useState("");
  useEffect(() => { const o = params.get("open"); if (o) ui.openDetail(o); }, [params]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setPage(1); setSel([]); }, [tab, typeIds, owner, status, scope, filter]);

  const body = { tab, type_ids: typeIds, owner_id: owner || null, status, scope, page, filter: filter.items.length ? filter : null };
  const q = useQuery<{ rows: Activity[]; total: number; counts: Record<string, number>; page_size: number }>({
    queryKey: ["activities", body], queryFn: () => api("/activities/query", { method: "POST", json: body }), enabled: view === "list",
  });
  const rows = q.data?.rows ?? [];
  async function bulk(action: string, extra: any = {}) {
    const r = await ui.act("/activities/bulk", { ids: sel, action, ...extra });
    if (r) { setSel([]); ui.flash(`${faDigits(r.done)} مورد انجام شد${r.skipped.length ? `، ${faDigits(r.skipped.length)} مورد رد شد` : ""}`); }
  }

  return (
    <div className="space-y-4">
      {ui.modals}
      <Glance title="فعالیت‌ها" description="تماس‌ها، جلسه‌ها و پیگیری‌ها؛ فهرست یا تقویم." icon={ListChecks}
        actions={<>
          <div className="flex rounded-md bg-field p-0.5" role="tablist" aria-label="نما">
            <button role="tab" aria-selected={view === "list"} onClick={() => setView("list")} className={cn("flex min-h-8 items-center gap-1 rounded-sm px-3 text-sm", view === "list" ? "bg-card font-bold shadow-sm" : "text-hint")}><List size={14} /> لیست</button>
            <button role="tab" aria-selected={view === "calendar"} onClick={() => setView("calendar")} className={cn("flex min-h-8 items-center gap-1 rounded-sm px-3 text-sm", view === "calendar" ? "bg-card font-bold shadow-sm" : "text-hint")}><CalendarDays size={14} /> تقویم</button>
          </div>
          <Button onClick={() => ui.openNew()}><Plus size={16} /> افزودن فعالیت</Button>
        </>}
        groups={q.data ? [{ caption: "وضعیت", tiles: [
          { label: "عقب‌افتاده", value: <Num>{faDigits(q.data.counts.overdue ?? 0)}</Num>, icon: AlertTriangle, tone: "danger", zero: !q.data.counts.overdue, onClick: () => setTab("overdue"), selected: tab === "overdue" },
          { label: "امروز", value: <Num>{faDigits(q.data.counts.today ?? 0)}</Num>, icon: CalendarCheck, tone: "warning", zero: !q.data.counts.today, onClick: () => setTab("today"), selected: tab === "today" },
          { label: "فردا", value: <Num>{faDigits(q.data.counts.tomorrow ?? 0)}</Num>, icon: CalendarClock, tone: "info", zero: !q.data.counts.tomorrow, onClick: () => setTab("tomorrow"), selected: tab === "tomorrow" },
          { label: "تا آخر هفته", value: <Num>{faDigits(q.data.counts.week ?? 0)}</Num>, icon: CalendarRange, tone: "success", zero: !q.data.counts.week, onClick: () => setTab("week"), selected: tab === "week" },
          { label: "این فهرست", value: <Num>{faDigits(q.data.total ?? 0)}</Num>, icon: ListChecks, tone: "brand", zero: !q.data.total },
        ] }] : []} />

      <Panel>
      <div className="space-y-2.5 p-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Select value={scope} onChange={(e) => setScope(e.target.value)} aria-label="دامنه">
            <option value="mine">فعالیت‌های من</option><option value="mine_to_others">فعالیت‌های من به دیگران</option><option value="all">همه</option>
          </Select>
          <Select value={owner} onChange={(e) => setOwner(e.target.value)} aria-label="مسئول">
            <option value="">همه مسئولین</option>
            {(users.data ?? []).map((u) => <option key={u.id} value={u.id}>{u.full_name}{u.deleted_at ? " (حذف‌شده)" : ""}</option>)}
          </Select>
          {view === "list" && (
            <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="وضعیت">
              <option value="open">انجام نشده</option><option value="done">انجام شده</option><option value="all">همه</option>
            </Select>
          )}
          {view === "list" && <Button variant="ghost" onClick={() => setAdv((a) => !a)}>فیلتر پیشرفته</Button>}
        </div>
        <div className="flex flex-wrap gap-1" aria-label="نوع فعالیت">
          <button onClick={() => setTypeIds([])} className={cn("rounded-full border px-2.5 py-0.5 text-xs", !typeIds.length ? "border-brand bg-brand-soft text-brand" : "border-line")}>همه فعالیت‌ها</button>
          {(types.data?.types ?? []).map((t) => (
            <button key={t.id} aria-pressed={typeIds.includes(t.id)} onClick={() => setTypeIds(typeIds.includes(t.id) ? typeIds.filter((x) => x !== t.id) : [...typeIds, t.id])}
              className={cn("flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs", typeIds.includes(t.id) ? "border-brand bg-brand-soft text-brand" : "border-line")}>
              <TypeIcon icon={t.icon} color={t.color} size={12} /> {t.name}
            </button>
          ))}
        </div>
        {adv && view === "list" && <FilterBuilder entity="activity" value={filter} onChange={setFilter} />}
      </div>

      {view === "calendar" ? <div className="p-3"><CalendarView ui={ui} scope={owner ? "all" : scope} ownerId={owner || undefined} typeIds={typeIds} /></div> : (
        <div className="px-2 pb-2">
          <div role="tablist" aria-label="بازه زمانی" className="flex flex-wrap gap-1 px-1 py-2 text-sm">
            {TABS.map(([k, l]) => (
              <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("rounded-lg px-3 py-1.5", tab === k ? "bg-brand-soft font-medium text-brand" : "text-hint")}>
                {l}{(k === "overdue" || k === "today") && q.data ? ` (${faDigits(q.data.counts[k])})` : ""}
              </button>
            ))}
          </div>
          {sel.length > 0 && (
            <div className="mb-3 flex flex-wrap items-center gap-2 rounded-lg bg-card p-2 text-sm">
              <span>{faDigits(sel.length)} مورد انتخاب شده</span>
              <Button variant="outline" onClick={() => bulk("done")}>انجام شد</Button>
              <DateField value={bulkDate} onChange={setBulkDate} />
              <Button variant="outline" onClick={() => bulk("reschedule", { due_date: bulkDate })}>تغییر تاریخ</Button>
              <Select value={bulkOwner} onChange={(e) => setBulkOwner(e.target.value)} aria-label="مسئول جدید">
                <option value="">مسئول جدید…</option>
                {(users.data ?? []).filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </Select>
              <Button variant="outline" disabled={!bulkOwner} onClick={() => bulk("reassign", { owner_id: bulkOwner })}>تغییر مسئول</Button>
            </div>
          )}
          {q.isLoading ? <ListSkeleton rows={6} /> : rows.length === 0 ? <Empty title="فعالیتی نیست" hint="از دکمه «افزودن فعالیت» یک فعالیت تازه بسازید." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-testid="activities-table">
                <thead className="text-xs text-hint">
                  <tr className="border-b text-right">
                    <th className="w-8 p-2"><input type="checkbox" aria-label="انتخاب همه" checked={sel.length === rows.length} onChange={(e) => setSel(e.target.checked ? rows.map((r) => r.id) : [])} /></th>
                    <th className="w-8" /><th className="min-w-40 p-2">عنوان</th><th className="p-2">اطلاعات</th><th className="min-w-28 p-2">زمان</th>
                    <th className="min-w-44 p-2">مرتبط با</th><th className="min-w-28 p-2">مسئول</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((a) => {
                    const linked = a.deal ?? a.case;
                    const linkedHref = a.deal ? `/deals/${a.deal.id}` : a.case ? `/cases/${a.case.id}` : null;
                    return (
                    <tr key={a.id} data-testid="activity-row" className="border-b hover:bg-ov">
                      <td className="p-2"><input type="checkbox" aria-label={`انتخاب ${a.title}`} checked={sel.includes(a.id)} onChange={(e) => setSel(e.target.checked ? [...sel, a.id] : sel.filter((x) => x !== a.id))} /></td>
                      <td><input type="checkbox" aria-label={`انجام ${a.title}`} checked={a.done} disabled={a.done || !a.can_edit} onChange={() => ui.complete(a)} /></td>
                      <td className="p-2"><button onClick={() => ui.openDetail(a.id)} className={cn("flex items-center gap-1 text-right font-medium hover:text-brand", a.done && "text-hint line-through")}><TypeIcon icon={a.type?.icon} color={a.type?.color} label={a.type?.name} />{a.title}</button></td>
                      <td className="p-2 text-xs text-hint">{a.has_description && "📝"} {a.comments > 0 && `💬${faDigits(a.comments)}`} {a.recurring && "🔁"} {a.chronic_delay && `⏳${faDigits(a.postponed_count)}`}</td>
                      <td className="whitespace-nowrap p-2">
                        <span className={a.overdue ? "font-bold text-danger" : ""}>{isoToJ(a.due_date)} {a.due_time ? faDigits(a.due_time) : ""}</span>
                        {a.overdue && <span className="mr-1 text-xs text-danger">(عقب‌افتاده)</span>}
                      </td>
                      <td className="p-2 text-xs">
                        {a.person ? <p className="text-text">{a.person.name} {a.person.mobile && <a className="text-brand" href={`tel:${a.person.mobile}`}>📞</a>}</p> : a.company ? <p className="text-text">{a.company.name}</p> : <p className="text-hint">—</p>}
                        {linked && linkedHref && <a className="block text-hint hover:text-brand" href={linkedHref}>{linked.title}</a>}
                      </td>
                      <td className="p-2"><span className="flex items-center gap-1.5 whitespace-nowrap"><Avatar name={a.owner.name} size={20} />{a.owner.name.split(/\s+/)[0]}</span></td>
                    </tr>
                  );})}
                </tbody>
              </table>
            </div>
          )}
          {q.data && q.data.total > q.data.page_size && (
            <div className="mt-3 flex items-center justify-center gap-2 text-sm">
              <Button variant="ghost" disabled={page === 1} onClick={() => setPage(page - 1)}>قبلی</Button>
              <span>صفحه {faDigits(page)} از {faDigits(Math.ceil(q.data.total / q.data.page_size))}</span>
              <Button variant="ghost" disabled={page * q.data.page_size >= q.data.total} onClick={() => setPage(page + 1)}>بعدی</Button>
            </div>
          )}
        </div>
      )}
      </Panel>
    </div>
  );
}

