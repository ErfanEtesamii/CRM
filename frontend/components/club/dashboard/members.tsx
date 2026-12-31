// Member list with its filters. Every filter in force is visible as a chip that can be removed on its own.
import { useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Building2, Cake, ChevronDown, ChevronLeft, ChevronRight, Globe, MoonStar, Repeat, SlidersHorizontal, Sparkles, Store, UserPlus, Users, X, type LucideIcon } from "lucide-react";
import dayjs from "dayjs";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Avatar, Button, Empty, Input, JalaliDateInput, ListSkeleton, Num, SearchInput, Select, cn } from "@/components/ui";
import { MONTHS, NO_FILTER, count, digits, grouped, pressable, tierColor, tint, type Filter } from "./shared";

const SEGMENT_ICON: Record<string, LucideIcon> = { "": Users, b2b: Building2, online: Globe, in_person: Store };
type Set = (patch: Partial<Filter>) => void;

function thisJalaliMonth() {
  return String(Number(new Intl.DateTimeFormat("en-US-u-ca-persian", { month: "numeric", timeZone: "Asia/Tehran" }).format(dayjs().toDate())));
}

function TierBadge({ name, color }: { name: string; color: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-bold" style={{ borderColor: tint(color, 45), background: tint(color, 14) }}>
      <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: color }} />{name}
    </span>
  );
}

/** the filters in force, as words; removing a chip clears exactly its own keys */
function chips(f: Filter, q: string, segments: any[], tiers: any[]) {
  const out: { label: string; clear: (keyof Filter | "q")[] }[] = [];
  const add = (label: string, ...clear: (keyof Filter | "q")[]) => out.push({ label, clear });
  if (q) add(`جستجو: ${q}`, "q");
  if (f.segment) add(`گروه: ${segments.find((s) => s.key === f.segment)?.label ?? ""}`, "segment");
  if (f.tier) add(`سطح: ${tiers.find((t) => t.id === f.tier)?.name ?? ""}`, "tier");
  if (f.joined) add(`عضو جدید: ${faDigits(f.joined)} روز اخیر`, "joined");
  if (f.from) add(`خرید از ${jDate(f.from)}`, "from");
  if (f.to) add(`خرید تا ${jDate(f.to)}`, "to");
  if (f.min) add(`مبلغ از ${grouped(f.min)} تومان`, "min");
  if (f.max) add(`مبلغ تا ${grouped(f.max)} تومان`, "max");
  if (f.omin) add(`دست‌کم ${faDigits(f.omin)} خرید`, "omin");
  if (f.omax) add(`حداکثر ${faDigits(f.omax)} خرید`, "omax");
  if (Number(f.idle) > 0) add(`${faDigits(f.idle)} روز بدون خرید`, "idle");
  if (f.month) add(`متولد ${MONTHS[Number(f.month) - 1]}`, "month");
  return out;
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return <fieldset className="min-w-0 rounded-lg border border-line bg-card p-3"><legend className="px-1 text-xs font-bold text-brand">{title}</legend><div className="grid grid-cols-2 gap-2">{children}</div></fieldset>;
}
const Lab = ({ text, children, wide }: { text: string; children: ReactNode; wide?: boolean }) => <div className={cn("min-w-0", wide && "col-span-2")}><span className="mb-1 block text-xs text-hint">{text}</span>{children}</div>;

export function Members({ q, setQ, f, set, reset, data, loading, page, setPage }: {
  q: string; setQ: (v: string) => void; f: Filter; set: Set; reset: () => void; data: any; loading: boolean; page: number; setPage: (p: number) => void;
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const segments: any[] = data?.segments ?? [];
  const tierList: any[] = data?.tiers ?? [];
  const members: any[] = data?.items ?? [];
  const total: number = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / (data?.page_size ?? 50)));
  const ranged = !!(f.from || f.to);
  const active = chips(f, q, segments, tierList);
  const advanced = [f.from, f.to, f.min, f.max, f.omin, f.omax, f.idle, f.month].filter(Boolean).length;
  const family: Record<string, number> = {};
  const colored = tierList.map((t) => { const k = t.segment ?? ""; const i = (family[k] = (family[k] ?? -1) + 1); return { ...t, fill: tierColor(t, i) }; });
  const shownTiers = colored.filter((t) => !f.segment || (f.segment === "b2b") === (t.segment === "b2b"));
  const month = thisJalaliMonth();
  const quick: { label: string; icon: LucideIcon; patch: Partial<Filter> }[] = [
    { label: "تازه‌عضوها", icon: UserPlus, patch: { joined: "30" } },
    { label: "خریداران تکراری", icon: Repeat, patch: { omin: "2" } },
    { label: "۹۰ روز بدون خرید", icon: MoonStar, patch: { idle: "90" } },
    { label: "متولدین این ماه", icon: Cake, patch: { month } },
  ];
  const remove = (keys: (keyof Filter | "q")[]) => keys.forEach((k) => (k === "q" ? setQ("") : set({ [k]: "" })));
  const columns = ["عضو", "گروه", "سطح", "امتیاز", "کیف پول", ranged ? "خرید در بازه" : "خرید ۱۲ ماه", ranged ? "آخرین خرید در بازه" : "آخرین خرید", ""];

  return (
    <section id="club-members" className="scroll-mt-20 space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-bold">فهرست اعضا</h2>
        {data && <span className="rounded-full bg-brand-soft px-3 text-sm font-bold text-brand" role="status">{count(total)} عضو</span>}
        <SearchInput placeholder="جستجوی نام یا شماره عضویت" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} className="ms-auto w-full sm:max-w-xs" />
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" role="group" aria-label="فیلتر گروه مشتری">
        {[{ key: "", label: "همه‌ی گروه‌ها", count: segments.reduce((a, s) => a + s.count, 0) }, ...segments].map((s) => {
          const I = SEGMENT_ICON[s.key] ?? Users; const on = f.segment === s.key;
          return (
            <button key={s.key} type="button" aria-pressed={on} onClick={() => set({ segment: s.key, tier: "" })}
              className={cn("flex items-center gap-3 rounded-xl border p-3 text-start", pressable, on ? "border-accent bg-brand-soft" : "border-line bg-card")}>
              <span className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-lg transition", on ? "bg-accent text-on-accent" : "bg-ov8 text-hint")}><I size={18} aria-hidden /></span>
              <span className="min-w-0"><span className="block truncate text-xs text-hint">{s.label}</span><span className="num block text-lg font-bold leading-7">{count(s.count)}</span></span>
            </button>
          );
        })}
      </div>

      <div className="overflow-hidden rounded-xl border border-line bg-card">
        <div className="space-y-3 border-b border-line p-3">
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="فیلتر سطح">
            <span className="w-10 text-xs text-hint">سطح</span>
            <button type="button" aria-pressed={!f.tier} onClick={() => set({ tier: "" })} className={cn("min-h-8 rounded-full border px-3 text-[13px] transition active:scale-95", !f.tier ? "border-accent bg-accent font-bold text-on-accent" : "border-line bg-card2 hover:border-accent")}>همه</button>
            {shownTiers.map((t) => { const on = f.tier === t.id; return (
              <button key={t.id} type="button" aria-pressed={on} onClick={() => set({ tier: on ? "" : t.id })}
                className={cn("inline-flex min-h-8 items-center gap-2 rounded-full border px-3 text-[13px] transition active:scale-95", on ? "font-bold" : "border-line bg-card2 hover:border-accent")}
                style={on ? { borderColor: t.fill, background: tint(t.fill, 22), boxShadow: `0 0 0 1px ${t.fill}` } : undefined}>
                <span aria-hidden className="h-2.5 w-2.5 rounded-full" style={{ background: t.fill }} />{t.name}<span className="text-xs text-hint">{count(t.count)}</span>
              </button>); })}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="w-10 text-xs text-hint">سریع</span>
            {quick.map((k) => { const on = Object.entries(k.patch).every(([key, v]) => f[key as keyof Filter] === v); return (
              <button key={k.label} type="button" aria-pressed={on} onClick={() => set(on ? Object.fromEntries(Object.keys(k.patch).map((key) => [key, ""])) : k.patch)}
                className={cn("inline-flex min-h-8 items-center gap-1.5 rounded-full border px-3 text-[13px] transition active:scale-95", on ? "border-accent bg-brand-soft font-bold text-brand" : "border-dashed border-[var(--border-strong)] hover:border-accent hover:text-brand")}>
                <k.icon size={14} aria-hidden />{k.label}</button>); })}
            <Button size="sm" variant="outline" className="ms-auto" aria-expanded={open} aria-controls="club-advanced" onClick={() => setOpen(!open)}>
              <SlidersHorizontal size={14} aria-hidden /> فیلترهای بیشتر
              {advanced > 0 && <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-accent px-1 text-[11px] text-on-accent">{faDigits(advanced)}</span>}
              <ChevronDown size={14} aria-hidden className={cn("transition", open && "rotate-180")} />
            </Button>
          </div>
        </div>

        {open && <div id="club-advanced" className="grid animate-rise gap-3 border-b border-line bg-card2 p-3 md:grid-cols-2 2xl:grid-cols-4">
          <Group title="تاریخ خرید">
            {([["from", "از"], ["to", "تا"]] as const).map(([k, l]) => <Lab key={k} text={l}><JalaliDateInput ariaLabel={`تاریخ خرید ${l}`} value={f[k]} onChange={(v) => set({ [k]: v })} clearable /></Lab>)}
          </Group>
          <Group title="مبلغ خرید (تومان)">
            {([["min", "از"], ["max", "تا"]] as const).map(([k, l]) => <Lab key={k} text={l}><Input aria-label={`مبلغ خرید ${l} (تومان)`} inputMode="numeric" dir="ltr" value={grouped(f[k])} onChange={(e) => set({ [k]: digits(e.target.value) })} /></Lab>)}
          </Group>
          <Group title="تعداد خرید">
            {([["omin", "از"], ["omax", "تا"]] as const).map(([k, l]) => <Lab key={k} text={l}><Input aria-label={`تعداد خرید ${l}`} inputMode="numeric" dir="ltr" value={faDigits(f[k])} onChange={(e) => set({ [k]: digits(e.target.value) })} /></Lab>)}
          </Group>
          <Group title="مشتری">
            <Lab text="بدون خرید (روز)"><Input aria-label="بدون خرید (روز)" inputMode="numeric" dir="ltr" value={faDigits(f.idle)} onChange={(e) => set({ idle: digits(e.target.value) })} /></Lab>
            <Lab text="ماه تولد"><Select aria-label="ماه تولد" className="w-full" value={f.month} onChange={(e) => set({ month: e.target.value })}><option value="">همه</option>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</Select></Lab>
          </Group>
        </div>}

        {active.length > 0 && <div className="flex flex-wrap items-center gap-2 border-b border-line bg-brand-soft px-3 py-2" aria-label="فیلترهای فعال">
          <Sparkles size={14} aria-hidden className="text-brand" />
          {active.map((c) => (
            <button key={c.label} type="button" onClick={() => remove(c.clear)} aria-label={`حذف فیلتر ${c.label}`}
              className="group inline-flex animate-pop items-center gap-1.5 rounded-full border border-accent bg-card py-0.5 pe-2 ps-3 text-xs font-medium transition hover:border-danger-solid hover:text-danger">
              {c.label}<X size={13} aria-hidden /></button>))}
          <Button size="sm" variant="link" className="ms-auto" onClick={reset}>حذف همه</Button>
        </div>}

        {loading ? <div className="p-4"><ListSkeleton rows={5} /></div> : members.length === 0 ?
          <Empty icon={<Users size={28} />} title={active.length ? "عضوی با این مشخصات پیدا نشد" : "فهرست اعضا خالی است"} action={active.length ? <Button size="sm" variant="secondary" onClick={reset}>حذف فیلترها</Button> : undefined} /> : <>
          <div className="overflow-x-auto max-md:hidden"><table className="w-full text-sm">
            <thead><tr>{columns.map((h, i) => <th key={i} className="whitespace-nowrap">{h}</th>)}</tr></thead>
            <tbody>{members.map((m) => (
              <tr key={m.id} className="group cursor-pointer" onClick={(e) => { if (!(e.target as HTMLElement).closest("a")) router.push(`/club-admin/members/${m.id}`); }}>
                <td><Link className="flex items-center gap-3" href={`/club-admin/members/${m.id}`}><Avatar name={m.name} id={m.id} size={36} />
                  <span className="min-w-0"><span className="block font-bold group-hover:text-brand">{m.name}</span><span className="block text-xs text-hint"><Num>{m.member_no}</Num></span></span></Link></td>
                <td className="whitespace-nowrap text-hint">{m.segment_label}</td>
                <td>{m.tier ? <TierBadge name={m.tier} color={colored.find((t) => t.id === m.tier_id)?.fill ?? "var(--accent)"} /> : "—"}</td>
                <td><b>{count(m.points_available)}</b>{m.points_pending ? <span className="block text-xs text-hint">+{count(m.points_pending)} در انتظار</span> : null}</td>
                <td><Num>{money(m.wallet_balance)}</Num></td>
                <td className="font-bold"><Num>{money(m.spend)}</Num></td>
                <td className="whitespace-nowrap text-hint">{m.last_purchase_at ? jDate(m.last_purchase_at) : "—"}</td>
                <td className="w-8"><ArrowLeft size={16} aria-hidden className="text-hint opacity-0 transition group-hover:-translate-x-1 group-hover:text-brand group-hover:opacity-100" /></td>
              </tr>))}</tbody>
          </table></div>
          <ul className="space-y-2 p-3 md:hidden">{members.map((m) => (
            <li key={m.id}><Link href={`/club-admin/members/${m.id}`} className={cn("flex items-center gap-3 rounded-lg border border-line bg-card2 p-3", pressable)}>
              <Avatar name={m.name} id={m.id} size={40} />
              <span className="min-w-0 flex-1">
                <span className="flex items-center justify-between gap-2"><span className="truncate font-bold">{m.name}</span>{m.tier && <TierBadge name={m.tier} color={colored.find((t) => t.id === m.tier_id)?.fill ?? "var(--accent)"} />}</span>
                <span className="mt-1 flex justify-between gap-2 text-xs text-hint"><Num>{money(m.spend)}</Num><span>{count(m.points_available)} امتیاز</span></span>
              </span></Link></li>))}</ul>
        </>}

        {pages > 1 && <nav className="flex items-center justify-center gap-3 border-t border-line p-3 text-sm" aria-label="صفحه‌بندی">
          <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronRight size={14} aria-hidden /> قبلی</Button>
          <span className="text-hint">صفحه {faDigits(page)} از {faDigits(pages)}</span>
          <Button size="sm" variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>بعدی <ChevronLeft size={14} aria-hidden /></Button>
        </nav>}
      </div>
    </section>
  );
}
