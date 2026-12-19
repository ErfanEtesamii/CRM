"use client";
// People / companies list (SPEC 3.2 screen 1): tabs, search, advanced filter, saved views,
// configurable columns, multi-select bulk actions, pagination.
import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Columns3, Filter, Plus, Star, UserCheck, UserPlus, Users, UsersRound, UserX } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Empty, Glance, Input, Modal, Num, Select } from "@/components/ui";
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
      case "title": return <Link className="font-medium text-brand hover:underline" href={`${base}/${it.id}`}>{it.title}{it.vip && <Star size={12} className="mr-1 inline text-warning" aria-label="VIP" />}</Link>;
      case "mobile": return <span dir="ltr">{faDigits(it.mobile)}</span>;
      case "companies": return (it.companies ?? []).map((c: any) => c.name).join("، ");
      case "groups": return <div className="flex flex-wrap gap-1">{(it.groups ?? []).map((g: any) => <Badge key={g.id}>{g.name}</Badge>)}</div>;
      case "created_at": return jDate(it.created_at);
      case "last_purchase_at": return it.last_purchase_at ? jDate(it.last_purchase_at) : "—";
      case "ltv": return it.ltv ? money(it.ltv) : "—";
      case "auto_code": return faDigits(it.auto_code);
      case "club_tier": return it.club_tier ?? "—";
      default: return it[c] ?? "—";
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
      <div className="flex flex-wrap items-center gap-2">
        <div role="tablist" className="flex rounded-lg border bg-card p-0.5 ">
          {(["person", "company"] as Entity[]).map((e) => (
            <button key={e} role="tab" aria-selected={entity === e} onClick={() => router.push(e === "person" ? "/people" : "/people?tab=companies")}
              className={`rounded-md px-3 py-1 text-sm ${entity === e ? "bg-accent text-on-accent" : ""}`}>{e === "person" ? "اشخاص" : "شرکت‌ها"}</button>
          ))}
        </div>
        <Input className="w-56" placeholder="جستجو با نام، موبایل، کد…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} aria-label="جستجو در فهرست" />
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
        <Button variant="outline" onClick={() => setShowFilter((x) => !x)}><Filter size={16} /> فیلتر پیشرفته{activeFilter ? ` (${faDigits(filter.items.length)})` : ""}</Button>
        <Button variant="ghost" onClick={() => setColsOpen(true)} aria-label="ستون‌ها"><Columns3 size={16} /></Button>
      </div>
      {showFilter && (
        <Card className="space-y-2">
          <FilterBuilder entity={entity} value={filter} onChange={(g) => { setFilter(g); setPage(1); }} />
          <div className="flex gap-2"><Button variant="ghost" onClick={saveView}>ذخیره به‌عنوان نما</Button>
            <Button variant="ghost" onClick={() => setFilter(emptyFilter)}>پاک کردن</Button></div>
        </Card>
      )}
      {sel.length > 0 && (
        <Card className="flex flex-wrap items-center gap-2 py-2">
          <span className="text-sm">{faDigits(sel.length)} مورد انتخاب شده</span>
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
        </Card>
      )}
      {msg && <p role="status" className="text-sm text-hint">{msg}</p>}
      <Card className="overflow-x-auto p-0">
        {items.length === 0 && !list.isLoading ? (
          <Empty title={entity === "person" ? "هنوز شخصی اینجا نیست" : "هنوز شرکتی اینجا نیست"} hint="با دکمه بالا اضافه کنید یا از «تنظیمات › ورود اطلاعات» فایل اکسل بارگذاری کنید." />
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-card text-hint ">
              <tr>
                <th className="w-8 p-3"><input type="checkbox" aria-label="انتخاب همه" checked={visibleIds.length > 0 && visibleIds.every((i: string) => sel.includes(i))}
                  onChange={(e) => setSel(e.target.checked ? Array.from(new Set([...sel, ...visibleIds])) : sel.filter((s) => !visibleIds.includes(s)))} /></th>
                {cols.map((c) => <th key={c} className="p-3 text-right font-medium">{COLS[entity].find((x) => x[0] === c)?.[1]}</th>)}
              </tr>
            </thead>
            <tbody>
              {items.map((it: any, i: number) => it.masked ? (
                <tr key={`m${i}`} className="border-t text-hint"><td /><td className="p-3" colSpan={cols.length}>{it.title} <Badge>پنهان</Badge></td></tr>
              ) : (
                <tr key={it.id} className="border-t hover:bg-ov ">
                  <td className="p-3"><input type="checkbox" aria-label={`انتخاب ${it.title}`} checked={sel.includes(it.id)}
                    onChange={(e) => setSel(e.target.checked ? [...sel, it.id] : sel.filter((s) => s !== it.id))} /></td>
                  {cols.map((c) => <td key={c} className="p-3">{cell(it, c)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      <div className="flex items-center justify-between text-sm text-hint">
        <span>{faDigits(list.data?.total ?? 0)} مورد</span>
        <div className="flex items-center gap-2">
          <Button variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>قبلی</Button>
          <span>صفحه {faDigits(page)} از {faDigits(pages)}</span>
          <Button variant="ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>بعدی</Button>
        </div>
      </div>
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
