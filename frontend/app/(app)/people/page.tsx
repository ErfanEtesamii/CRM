"use client";
// People / companies list (SPEC 3.2 screen 1): tabs, search, advanced filter, saved views,
// configurable columns, multi-select bulk actions, pagination.
import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, ChevronLeft, ChevronRight, Columns3, Filter, Plus, Star, UserCheck, UserPlus, Users, UsersRound, UserX } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, cn, Empty, ErrorState, Glance, ListSkeleton, Modal, Num, SearchInput, Select } from "@/components/ui";
import { SegTabs } from "@/components/ui/seg-tabs";
import FilterBuilder from "@/components/filter-builder";
import ContactForm from "@/components/people/contact-form";
import SendDialog from "@/components/sms/send-dialog";

type Entity = "person" | "company";
const COLS: Record<Entity, [string, string][]> = {
  person: [["title", "نام"], ["mobile", "موبایل"], ["companies", "شرکت"], ["city", "شهر"], ["groups", "گروه‌ها"],
    ["owner", "مسئول"], ["created_at", "تاریخ ثبت"], ["ltv", "ارزش طول عمر"], ["last_purchase_at", "آخرین خرید"],
    ["club_tier", "سطح باشگاه"], ["auto_code", "کد"]],
  company: [["title", "نام"], ["mobile", "تلفن"], ["industry", "صنعت"], ["city", "شهر"], ["groups", "گروه‌ها"],
    ["owner", "مسئول"], ["created_at", "تاریخ ثبت"], ["auto_code", "کد"]],
};
const DEFAULT_COLS: Record<Entity, string[]> = {
  person: ["title", "mobile", "companies", "city", "groups", "owner", "created_at"],
  company: ["title", "mobile", "industry", "city", "groups", "owner", "created_at"],
};
const emptyFilter = { op: "and" as const, items: [] as any[] };

const AVATAR_TONES = ["bg-brand-soft text-brand", "bg-success-soft text-success", "bg-warning-soft text-warning", "bg-info-soft text-info", "bg-purple-soft text-purple"];

/** Initials circle; the colour is derived from the name so a contact keeps it across pages. */
function Avatar({ name, small }: { name: string; small?: boolean }) {
  const words = (name || "").trim().split(/\s+/).filter(Boolean);
  const initials = words.length > 1 ? `${words[0][0]}\u200c${words[words.length - 1][0]}` : (words[0]?.[0] ?? "؟");
  const tone = AVATAR_TONES[Array.from(name || "").reduce((n, ch) => n + ch.charCodeAt(0), 0) % AVATAR_TONES.length];
  return <span aria-hidden className={cn("flex shrink-0 items-center justify-center rounded-full font-bold", tone, small ? "h-6 w-6 text-[10px]" : "h-9 w-9 text-xs")}>{initials}</span>;
}

const none = <span className="text-hint/60">—</span>;

function loadCols(e: Entity) {
  try { return JSON.parse(localStorage.getItem(`crm.cols.${e}`) || "null") || DEFAULT_COLS[e]; } catch { return DEFAULT_COLS[e]; }
}

function PeopleList() {
  const sp = useSearchParams();
  const router = useRouter();
  const qc = useQueryClient();
  const entity: Entity = sp.get("tab") === "companies" ? "company" : "person";
  const [q, setQ] = useState("");
  const [group, setGroup] = useState("");
  const [filter, setFilter] = useState<any>(emptyFilter);
  const [showFilter, setShowFilter] = useState(false);
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<string[]>([]);
  const [cols, setCols] = useState<string[]>(DEFAULT_COLS[entity]);
  const [colsOpen, setColsOpen] = useState(false);
  const [create, setCreate] = useState(false);
  const [bulk, setBulk] = useState<string>("");
  const [msg, setMsg] = useState("");
  const [smsOpen, setSmsOpen] = useState(false);
  useEffect(() => { setCols(loadCols(entity)); setSel([]); setPage(1); setFilter(emptyFilter); setGroup(""); }, [entity]);

  const activeFilter = filter.items.length ? filter : null;
  const body = { q: q || null, group_id: group || null, filter: activeFilter, page, size: 25 };
  const list = useQuery({ queryKey: ["contacts", entity, body],
    queryFn: () => api(entity === "person" ? "/people/query" : "/companies/query", { method: "POST", json: body }) });
  const groups = useQuery({ queryKey: ["contact-groups", entity], queryFn: () => api(`/contact-groups?entity=${entity}`) });
  const views = useQuery({ queryKey: ["saved-filters", entity], queryFn: () => api(`/saved-filters/${entity}`) });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const stats = useQuery({ queryKey: ["contacts", "stats"], queryFn: () => api("/contacts/stats") });
  const st = stats.data?.[entity] ?? {};
  const items = list.data?.items ?? [];
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / 25));
  const visibleIds = items.filter((i: any) => i.id).map((i: any) => i.id);
  const base = entity === "person" ? "/people" : "/companies";

  async function runBulk(action: string, extra: any = {}) {
    try {
      const r = await api(`${base}/bulk`, { method: "POST", json: { ids: sel, action, ...extra } });
      setMsg(`${faDigits(r.affected)} مورد انجام شد`);
      setSel([]); setBulk("");
      qc.invalidateQueries({ queryKey: ["contacts"] });
    } catch (e) { setMsg((e as ApiError).message); }
  }
  async function runBulkRaw(action: string, extra: any = {}) {
    try {
      const r = await api(`${base}/bulk`, { method: "POST", json: { ids: sel, action, ...extra } });
      setSel([]); setBulk("");
      qc.invalidateQueries({ queryKey: ["contacts"] });
      return r;
    } catch (e) { setMsg((e as ApiError).message); return null; }
  }
  async function exportNow() {
    try {
      await api("/exports", { method: "POST", json: { entity, filter: activeFilter, columns: [] } });
      setMsg("فایل خروجی ساخته شد؛ از «تنظیمات › خروجی» دانلود کنید");
    } catch (e) { setMsg((e as ApiError).message); }
  }
  async function saveView() {
    const name = prompt("نام نما:");
    if (!name) return;
    await api("/saved-filters", { method: "POST", json: { entity, name, filter: activeFilter ?? {}, columns: cols } });
    qc.invalidateQueries({ queryKey: ["saved-filters", entity] });
  }

  const cell = (it: any, c: string) => {
    switch (c) {
      case "title": return (
        <div className="flex items-center gap-3">
          <Avatar name={it.title} />
          <Link className="max-w-[18rem] truncate font-bold text-text transition hover:text-brand hover:underline" title={it.title} href={`${base}/${it.id}`}><bdi>{it.title}</bdi></Link>
          {it.vip && <Star size={13} className="shrink-0 fill-current text-warning" aria-label="VIP" />}
        </div>
      );
      case "mobile": return it.mobile ? <a href={`tel:${it.mobile}`} dir="ltr" className="whitespace-nowrap tracking-wide hover:text-brand">{faDigits(it.mobile)}</a> : none;
      case "companies": return (it.companies ?? []).map((c: any) => c.name).join("، ") || none;
      case "groups": return it.groups?.length ? <div className="flex flex-wrap gap-1">{it.groups.map((g: any) => <Badge key={g.id} tone="brand">{g.name}</Badge>)}</div> : none;
      case "owner": return it.owner ? <span className="flex items-center gap-2 whitespace-nowrap"><Avatar name={it.owner} small />{it.owner}</span> : <Badge tone="warning">بی‌مسئول</Badge>;
      case "created_at": return <span className="whitespace-nowrap text-hint">{jDate(it.created_at)}</span>;
      case "last_purchase_at": return it.last_purchase_at ? <span className="whitespace-nowrap">{jDate(it.last_purchase_at)}</span> : none;
      case "ltv": return it.ltv ? <span className="whitespace-nowrap font-bold">{money(it.ltv)}</span> : none;
      case "auto_code": return <span className="text-hint">{faDigits(it.auto_code)}</span>;
      case "club_tier": return it.club_tier ? <Badge tone="warning">{it.club_tier}</Badge> : none;
      default: return it[c] || none;
    }
  };

  return (
    <div className="space-y-4">
      <Glance title="اشخاص و شرکت‌ها" description="مخاطبان، سازمان‌ها و گروه‌بندی آن‌ها." icon={entity === "person" ? Users : Building2}
        actions={<><Button variant="outline" onClick={exportNow}>خروجی اکسل</Button><Button onClick={() => setCreate(true)}><Plus size={16} /> {entity === "person" ? "شخص جدید" : "شرکت جدید"}</Button></>}
        groups={list.data ? [{ caption: entity === "person" ? "اشخاص" : "شرکت‌ها", tiles: [
          { label: entity === "person" ? "شخص" : "شرکت", value: <Num>{faDigits(st.total ?? list.data.total ?? 0)}</Num>, icon: entity === "person" ? Users : Building2, tone: "brand", zero: !(st.total ?? list.data.total) },
          { label: "جدید ۳۰ روز", value: <Num>{faDigits(st.new_month ?? 0)}</Num>, icon: UserPlus, tone: "success", zero: !st.new_month },
          { label: "VIP", value: <Num>{faDigits(st.vip ?? 0)}</Num>, icon: Star, tone: "warning", zero: !st.vip },
          { label: "بی‌مسئول", value: <Num>{faDigits(st.no_owner ?? 0)}</Num>, icon: UserX, tone: "danger", zero: !st.no_owner },
          { label: "مال من", value: <Num>{faDigits(st.mine ?? 0)}</Num>, icon: UserCheck, tone: "info", zero: !st.mine },
          { label: "گروه", value: <Num>{faDigits(Array.isArray(groups.data) ? groups.data.length : 0)}</Num>, icon: UsersRound, tone: "neutral", zero: !(Array.isArray(groups.data) && groups.data.length) },
        ] }] : []} />
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-card p-3 shadow-sm">
        <SegTabs items={[{ key: "person", label: "اشخاص", icon: Users }, { key: "company", label: "شرکت‌ها", icon: Building2 }]}
          value={entity} onChange={(e) => router.push(e === "person" ? "/people" : "/people?tab=companies")} />
        <SearchInput className="min-w-[14rem] flex-1" placeholder="جستجو با نام، موبایل، کد…" value={q} aria-label="جستجو در فهرست"
          onChange={(e) => { setQ(e.target.value); setPage(1); }} onClear={() => { setQ(""); setPage(1); }} />
        <Select className="w-40" value={group} onChange={(e) => { setGroup(e.target.value); setPage(1); }} aria-label="گروه">
          <option value="">همه گروه‌ها</option>
          {(groups.data ?? []).map((g: any) => <option key={g.id} value={g.id}>{g.name} ({faDigits(g.count)})</option>)}
        </Select>
        <Select className="w-44" value="" aria-label="نماهای ذخیره‌شده" onChange={(e) => {
          const v = (views.data ?? []).find((x: any) => String(x.id) === e.target.value);
          if (v) { setFilter(v.filter?.op ? v.filter : emptyFilter); if (v.columns?.length) setCols(v.columns); setPage(1); }
        }}>
          <option value="">نماهای ذخیره‌شده</option>
          {(views.data ?? []).map((v: any) => <option key={v.id} value={v.id}>{v.name}</option>)}
        </Select>
        <Button variant={activeFilter || showFilter ? "secondary" : "outline"} onClick={() => setShowFilter((x) => !x)}><Filter size={16} /> فیلتر پیشرفته{activeFilter ? ` (${faDigits(filter.items.length)})` : ""}</Button>
        <Button variant="outline" className="px-3" onClick={() => setColsOpen(true)} aria-label="ستون‌ها" title="ستون‌ها"><Columns3 size={16} /></Button>
      </div>
      {showFilter && (
        <Card className="space-y-2">
          <FilterBuilder entity={entity} value={filter} onChange={(g) => { setFilter(g); setPage(1); }} />
          <div className="flex gap-2"><Button variant="ghost" onClick={saveView}>ذخیره به‌عنوان نما</Button>
            <Button variant="ghost" onClick={() => setFilter(emptyFilter)}>پاک کردن</Button></div>
        </Card>
      )}
      {sel.length > 0 && (
        <div className="sticky top-2 z-20 flex flex-wrap items-center gap-2 rounded-xl border border-accent bg-card p-3 shadow-md">
          <span className="me-2 text-sm font-bold">{faDigits(sel.length)} مورد انتخاب شده</span>
          <Button variant="outline" onClick={() => setBulk("add_group")}>افزودن به گروه</Button>
          <Button variant="outline" onClick={() => setBulk("change_owner")}>تغییر مسئول</Button>
          <Button variant="outline" onClick={() => runBulk("set_vip")}>VIP</Button>
          {entity === "person" && <Button variant="outline" onClick={() => setSmsOpen(true)}>ارسال پیامک</Button>}
          {entity === "person" && (
            <Button variant="outline" onClick={async () => {
              const r = await runBulkRaw("enroll_club");
              if (r) setMsg(`${faDigits(r.affected)} عضو شدند؛ ${faDigits(r.already_member)} قبلاً عضو بودند؛ ${faDigits(r.skipped_no_mobile)} بدون موبایل`);
            }}>عضویت در باشگاه</Button>
          )}
          {entity === "person" && sel.length === 2 && <Button variant="outline" onClick={() => router.push(`/merge?entity=person&a=${sel[0]}&b=${sel[1]}`)}>ادغام این دو</Button>}
          <Button variant="danger" onClick={() => confirm("موارد انتخاب‌شده حذف شوند؟") && runBulk("delete")}>حذف</Button>
          <Button variant="ghost" className="ms-auto" onClick={() => setSel([])}>لغو انتخاب</Button>
        </div>
      )}
      {msg && <p role="status" className="text-sm text-hint">{msg}</p>}
      <section className="overflow-hidden rounded-xl border border-line bg-card shadow-sm">
        {list.isError ? <ErrorState onRetry={() => list.refetch()} /> : list.isLoading ? <div className="p-4"><ListSkeleton rows={8} /></div> : items.length === 0 ? (
          q || group || activeFilter
            ? <Empty title="موردی پیدا نشد" hint="عبارت جستجو، گروه یا فیلتر را تغییر دهید." />
            : <Empty title={entity === "person" ? "هنوز شخصی اینجا نیست" : "هنوز شرکتی اینجا نیست"} hint="با دکمه بالا اضافه کنید یا از «تنظیمات › ورود اطلاعات» فایل اکسل بارگذاری کنید." />
        ) : (
          <div className="overflow-x-auto p-2">
            <table className="w-full text-sm">
              <thead>
                <tr>
                  <th className="w-10"><input type="checkbox" aria-label="انتخاب همه" checked={visibleIds.length > 0 && visibleIds.every((i: string) => sel.includes(i))}
                    onChange={(e) => setSel(e.target.checked ? Array.from(new Set([...sel, ...visibleIds])) : sel.filter((s) => !visibleIds.includes(s)))} /></th>
                  {cols.map((c) => <th key={c}>{COLS[entity].find((x) => x[0] === c)?.[1]}</th>)}
                </tr>
              </thead>
              <tbody>
                {items.map((it: any, i: number) => it.masked ? (
                  <tr key={`m${i}`} className="text-hint"><td /><td colSpan={cols.length}>{it.title} <Badge>پنهان</Badge></td></tr>
                ) : (
                  <tr key={it.id} className={cn(sel.includes(it.id) && "!bg-brand-soft")}>
                    <td><input type="checkbox" aria-label={`انتخاب ${it.title}`} checked={sel.includes(it.id)}
                      onChange={(e) => setSel(e.target.checked ? [...sel, it.id] : sel.filter((s) => s !== it.id))} /></td>
                    {cols.map((c) => <td key={c}>{cell(it, c)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-2.5 text-sm text-hint">
          <span>{faDigits(list.data?.total ?? 0)} مورد</span>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronRight size={14} aria-hidden /> قبلی</Button>
            <span className="rounded-md bg-card2 px-3 py-1 text-xs font-bold text-text">صفحه {faDigits(page)} از {faDigits(pages)}</span>
            <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>بعدی <ChevronLeft size={14} aria-hidden /></Button>
          </div>
        </div>
      </section>
      <ContactForm entity={entity} open={create} onClose={() => setCreate(false)} onSaved={(id) => router.push(`${base}/${id}`)} />
      <Modal open={colsOpen} onClose={() => setColsOpen(false)} title="ستون‌ها">
        {COLS[entity].map(([k, l]) => (
          <label key={k} className="flex items-center gap-2 py-1 text-sm">
            <input type="checkbox" disabled={k === "title"} checked={cols.includes(k)} onChange={(e) => {
              const next = e.target.checked ? COLS[entity].map((x) => x[0]).filter((x) => x === k || cols.includes(x)) : cols.filter((x) => x !== k);
              setCols(next);
              try { localStorage.setItem(`crm.cols.${entity}`, JSON.stringify(next)); } catch {}
            }} /> {l}
          </label>
        ))}
      </Modal>
      <Modal open={bulk === "add_group"} onClose={() => setBulk("")} title="افزودن به گروه">
        <div className="space-y-1">{(groups.data ?? []).map((g: any) => <Button key={g.id} variant="ghost" className="w-full justify-start" onClick={() => runBulk("add_group", { group_id: g.id })}>{g.name}</Button>)}</div>
      </Modal>
      <Modal open={bulk === "change_owner"} onClose={() => setBulk("")} title="تغییر مسئول">
        <div className="space-y-1">{(users.data ?? []).filter((u: any) => u.is_active).map((u: any) => <Button key={u.id} variant="ghost" className="w-full justify-start" onClick={() => runBulk("change_owner", { owner_id: u.id })}>{u.full_name}</Button>)}</div>
      </Modal>
      <SendDialog open={smsOpen} onClose={() => setSmsOpen(false)}
        initialPeople={items.filter((i: any) => sel.includes(i.id)).map((i: any) => ({ id: i.id, title: i.title }))} />
    </div>
  );
}

export default function Page() {
  return <Suspense><PeopleList /></Suspense>;
}
