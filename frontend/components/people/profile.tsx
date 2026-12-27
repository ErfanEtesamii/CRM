"use client";
// Person / company profile (SPEC 3.2 screens 2-3): info column on the right, work area on the left.
import { Fragment, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Copy, Mail, MapPin, MessageCircle, MessageSquare, MoreVertical, Pencil, Phone, Send, Star, UserRound } from "lucide-react";
import CallButton from "@/components/acquisition/call-button";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Empty, Input, Modal, Num, Select, ListSkeleton, useFlash } from "@/components/ui";
import MemberCard from "@/components/club/member-card";
import SendDialog from "@/components/sms/send-dialog";
import ContactForm from "@/components/people/contact-form";
import RecordWork, { useRecordTimeline, workEntries } from "@/components/activities/record-work";
import { useActivityUI } from "@/components/activities/activity-ui";

type Entity = "person" | "company";
const PERIODS = [["", "غیرفعال"], ["weekly", "هفتگی"], ["biweekly", "دو هفته یک‌بار"], ["monthly", "ماهانه"],
  ["quarterly", "سه‌ماهه"], ["semiannual", "شش‌ماهه"], ["yearly", "سالانه"]];
const TABS = [["all", "همه"], ["activities", "فعالیت‌ها"], ["notes", "یادداشت‌ها"], ["attachments", "پیوست‌ها"], ["changes", "سابقه"]];
const intl = (n: string) => n.replace(/^0/, "98");

export default function Profile({ entity, id }: { entity: Entity; id: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const base = entity === "person" ? "/people" : "/companies";
  const d = useQuery({ queryKey: [entity, id], queryFn: () => api(`${base}/${id}`) });
  const hist = useQuery({ queryKey: [entity, id, "history"], queryFn: () => api(`${base}/${id}/history`), enabled: !!d.data?.id });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const tl = useRecordTimeline(`${entity}_id=${id}`);
  const actUi = useActivityUI();
  const [edit, setEdit] = useState(false);
  const [menu, setMenu] = useState(false);
  const [smsTo, setSmsTo] = useState<string | null>(null);
  const [mergeOpen, setMergeOpen] = useState(false);
  const [surveyOpen, setSurveyOpen] = useState(false);
  const [tab, setTab] = useState("all");
  const setToast = useFlash();
  async function togglePin() {
    try {
      const r = await api(`${base}/${id}/pin`, { method: "POST" });
      refresh();
      setToast(r.pinned ? "پین شد" : "از پین‌شده‌ها حذف شد");
    } catch (e) { setToast((e as ApiError).message); }
  }
  useEffect(() => { if (d.data?.merged_into_id) router.replace(`${base}/${d.data.merged_into_id}`); }, [d.data, router, base]);
  const refresh = () => { qc.invalidateQueries({ queryKey: [entity, id] }); };

  if (d.error) return <Empty title="پیدا نشد" hint={(d.error as Error).message} />;
  const p = d.data;
  if (!p || p.merged_into_id) return <ListSkeleton rows={6} />;
  const title = entity === "person" ? p.display_name : p.name;

  async function patch(json: any) {
    try { await api(`${base}/${id}`, { method: "PATCH", json }); refresh(); } catch (e) { setToast((e as ApiError).message); }
  }
  async function followup(period: string) {
    await api(`${base}/${id}/followup`, { method: "POST", json: { period: period || null } });
    refresh();
  }
  async function remove() {
    if (!confirm(`«${title}» حذف شود؟`)) return;
    try { await api(`${base}/${id}`, { method: "DELETE" }); router.push(entity === "person" ? "/people" : "/people?tab=companies"); }
    catch (e) { setToast((e as ApiError).message); }
  }
  const copy = (t: string) => { navigator.clipboard?.writeText(t); setToast("کپی شد"); };
  const changes = hist.data?.changes ?? [];
  const timeline = tab === "changes" || tab === "all" ? changes : [];
  const work = workEntries(tl.data, tab, () => qc.invalidateQueries({ queryKey: ["timeline", `${entity}_id=${id}`] }), actUi)
    .sort((x, y) => (y.at > x.at ? 1 : -1));

  const person = entity === "person";
  const mobile: string | undefined = p.phones.find((x: any) => x.kind === "mobile")?.number_norm ?? p.phones[0]?.number_norm;
  const subtitle = person ? [p.job_title, p.companies[0]?.name].filter(Boolean).join("، ") : p.industry;
  const heroBtn = "inline-flex min-h-10 items-center gap-2 rounded-md bg-rail-on px-3.5 text-sm font-bold text-rail-fg transition hover:bg-rail-hover";
  const heroField = "mt-1 block min-w-44";
  const item = "w-full rounded-md p-2 text-start hover:bg-ov";

  return (
    <div className="space-y-4">
      {person && <SendDialog open={!!smsTo} onClose={() => setSmsTo(null)} number={smsTo ?? undefined} />}

      <header className="rounded-xl bg-rail p-5 text-rail-fg shadow-md md:p-6">
        <div className="flex items-start gap-4">
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-accent text-2xl font-extrabold text-on-accent" aria-hidden>{title?.[0]}</div>
          <div className="min-w-0 flex-1">
            <h1 className="break-words text-2xl font-extrabold leading-snug">{title} {p.vip && <Star size={18} className="inline text-accent" aria-label="VIP" />}</h1>
            {subtitle && <p className="text-sm opacity-80">{subtitle}</p>}
            <div className="mt-1 flex flex-wrap gap-1.5">
              {p.system && <Badge tone="amber">رکورد سیستمی</Badge>}
              {p.groups.map((g: any) => <Badge key={g.id} tone="brand">{g.name}</Badge>)}
            </div>
          </div>
          <div className="relative">
            <button type="button" className={heroBtn} aria-label="منو" aria-expanded={menu} onClick={() => setMenu((m) => !m)}><MoreVertical size={18} /></button>
            {menu && (
              <div className="absolute end-0 z-20 mt-1 w-44 rounded-lg border border-line bg-card p-1 text-sm text-text shadow-lg" onMouseLeave={() => setMenu(false)}>
                <button className={item} onClick={() => { togglePin(); setMenu(false); }}>{p.pinned ? "حذف پین" : "پین"}</button>
                <button className={item} onClick={() => { setEdit(true); setMenu(false); }}>ویرایش</button>
                {person && <button className={item} onClick={() => { setSurveyOpen(true); setMenu(false); }}>ارسال نظرسنجی</button>}
                <button className={item} onClick={() => { setMergeOpen(true); setMenu(false); }}>ادغام با…</button>
                <button className={`${item} text-danger`} onClick={remove}>حذف</button>
              </div>
            )}
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-wrap gap-2">
            {mobile && <a className={heroBtn} href={`tel:${mobile}`}><Phone size={16} aria-hidden />تماس</a>}
            {mobile && person && <button type="button" className={heroBtn} onClick={() => setSmsTo(mobile)}><MessageSquare size={16} aria-hidden />ارسال پیامک</button>}
            {mobile && <a className={heroBtn} href={`https://wa.me/${intl(mobile)}`} target="_blank" rel="noreferrer"><MessageCircle size={16} aria-hidden />واتس‌اپ</a>}
            <button type="button" className={heroBtn} onClick={() => setEdit(true)}><Pencil size={16} aria-hidden />ویرایش</button>
          </div>
          <div className="flex flex-wrap gap-3 text-xs">
            <label className="block"><span className="opacity-70">مسئول</span>
              <Select className={heroField} value={p.owner_id ?? ""} onChange={(e) => patch({ owner_id: e.target.value || null })} aria-label="مسئول">
                <option value="">—</option>
                {(users.data ?? []).filter((u: any) => u.is_active || u.id === p.owner_id).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </Select>
            </label>
            <label className="block"><span className="opacity-70">پیگیری دوره‌ای{p.followup.next_due_jalali && `، بعدی: ${p.followup.next_due_jalali}`}</span>
              <Select className={heroField} value={p.followup.period ?? ""} onChange={(e) => followup(e.target.value)} aria-label="پیگیری دوره‌ای">
                {PERIODS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </Select>
            </label>
          </div>
        </div>
      </header>

      {person && <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-line bg-line shadow-sm md:grid-cols-4">
        {([["ارزش طول عمر", money(p.stats.ltv)], ["تعداد خرید", faDigits(p.stats.orders_count)], ["میانگین سفارش", money(p.stats.avg_order)],
          ["آخرین خرید", p.stats.last_purchase_at ? jDate(p.stats.last_purchase_at) : "ندارد"]] as const).map(([l, v]) =>
          <div key={l} className="bg-card p-4"><div className="text-xs text-hint">{l}</div><div className="mt-1 font-extrabold"><Num>{v}</Num></div></div>)}
      </div>}

      <div className="grid items-start gap-4 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <div className="space-y-4">
          <Card title="اطلاعات تماس">
            <div className="space-y-2 text-sm">
              {p.phones.map((ph: any) => (
                <div key={ph.id} className="rounded-lg border border-line p-3">
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-hint">{ph.kind_label}</span>
                    {ph.is_shared && <Badge tone="amber">مشترک</Badge>}
                    {ph.sms_opt_out && <Badge tone="red">لغو پیامک</Badge>}
                    <span dir="ltr" className="ms-auto text-base font-bold">{faDigits(ph.number)}</span>
                  </div>
                  <div className="mt-2 flex items-center justify-end gap-1">
                    <CallButton number={ph.number_norm} />
                    <button onClick={() => copy(ph.number_norm)} aria-label="کپی" title="کپی" className={ACT}><Copy size={15} /></button>
                    <button type="button" onClick={() => setSmsTo(ph.number_norm)} aria-label="پیامک" title="پیامک" className={ACT}><MessageSquare size={15} /></button>
                    <a href={`https://wa.me/${intl(ph.number_norm)}`} target="_blank" rel="noreferrer" aria-label="واتس‌اپ" title="واتس‌اپ" className={ACT}><MessageCircle size={15} /></a>
                    <a href={`https://t.me/+${intl(ph.number_norm)}`} target="_blank" rel="noreferrer" aria-label="تلگرام" title="تلگرام" className={ACT}><Send size={15} /></a>
                  </div>
                </div>
              ))}
              {p.phones.length === 0 && <p className="text-hint">شماره‌ای ثبت نشده است.</p>}
              {p.emails.map((e: string) => <p key={e} className="flex items-center gap-2"><Mail size={15} className="text-brand" /><a dir="ltr" href={`mailto:${e}`}>{e}</a></p>)}
              {p.addresses.map((a: any) => (
                <p key={a.id} className="flex items-start gap-2"><MapPin size={15} className="mt-1 shrink-0 text-brand" /><span>{[a.province, a.city, a.address_line].filter(Boolean).join("، ")}
                  {a.postal_code && <span> کد پستی <span dir="ltr">{faDigits(a.postal_code)}</span></span>}</span></p>
              ))}
              <dl className="grid grid-cols-2 gap-x-2 gap-y-1.5 border-t border-line pt-3 text-xs">
                <dt className="text-hint">کد اتوماتیک</dt><dd>{faDigits(p.auto_code)}</dd>
                <dt className="text-hint">کد دستی</dt><dd>{p.manual_code ? faDigits(p.manual_code) : "—"}</dd>
                {person && <><dt className="text-hint">تاریخ تولد</dt><dd>{p.birthday_jalali ?? "—"}</dd></>}
                {person && p.name_raw && <><dt className="text-hint">نام در فروشگاه</dt><dd dir="ltr" className="text-right">{p.name_raw}</dd></>}
                {!person && <><dt className="text-hint">شناسه ملی</dt><dd>{faDigits(p.national_id) || "—"}</dd>
                  <dt className="text-hint">کد اقتصادی</dt><dd>{faDigits(p.economic_code) || "—"}</dd>
                  <dt className="text-hint">صنعت</dt><dd>{p.industry ?? "—"}</dd></>}
                <dt className="text-hint">ایجادکننده</dt><dd>{p.created_by ?? "سیستم"}</dd>
                <dt className="text-hint">تاریخ ثبت</dt><dd>{jDate(p.created_at)}</dd>
                {person && <><dt className="text-hint">کانال‌ها</dt><dd>{p.stats.channels.join("، ") || "—"}</dd>
                  <dt className="text-hint">سگمنت</dt><dd>{p.stats.rfm_segment ?? "—"}</dd></>}
              </dl>
              {p.notes_summary && <p className="whitespace-pre-line break-words border-t border-line pt-3 text-xs">{p.notes_summary}</p>}
            </div>
          </Card>

          {p.custom_defs.length > 0 && (
            <Card title="فیلدهای اضافه">
              <dl className="grid grid-cols-2 gap-1 text-sm">{p.custom_defs.map((cd: any) => <Fragment key={cd.id}><dt className="text-hint">{cd.label}</dt><dd>{String(p.custom[cd.id] ?? "—")}</dd></Fragment>)}</dl>
            </Card>
          )}

          {person ? (p.companies.length > 0 && <Card title="شرکت‌ها">
            <div className="space-y-1 text-sm">{p.companies.map((c: any) => <Link key={c.id} href={`/companies/${c.id}`} className="flex items-center gap-2 rounded-md p-2 hover:bg-ov">
              <Building2 size={16} className="shrink-0 text-brand" /><span className="font-medium">{c.name}</span>{c.role && <span className="text-xs text-hint">{c.role}</span>}</Link>)}</div></Card>
          ) : (
            <Card title="اشخاص این شرکت">
              <div className="space-y-1 text-sm">{p.people.length === 0 ? <p className="text-hint">هنوز کسی به این شرکت وصل نشده است.</p> :
                p.people.map((x: any, i: number) => x.masked ? <p key={i} className="p-2 text-hint">{x.name} (پنهان)</p> :
                  <Link key={x.id} href={`/people/${x.id}`} className="flex items-center gap-2 rounded-md p-2 hover:bg-ov">
                    <UserRound size={16} className="shrink-0 text-brand" /><span className="font-medium">{x.name}</span>{x.role && <span className="text-xs text-hint">{x.role}</span>}</Link>)}</div>
            </Card>
          )}

          {person && <MemberCard personId={p.id} />}
          <OpenItems entity={entity} id={id} />
        </div>

        <div className="min-w-0 space-y-4">
          {actUi.modals}
          <RecordWork param={`${entity}_id=${id}`} noteTarget={{ [`${entity}_id`]: id }}
            links={person ? { person: { id, title } } : { company: { id, title } }} />
          <Card title="تاریخچه">
            <div className="mb-4 flex flex-wrap gap-1.5" role="tablist">
              {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                className={`rounded-full px-3.5 py-1 text-sm transition ${tab === k ? "bg-accent font-bold text-on-accent" : "bg-ov text-hint hover:text-text"}`}>{l}</button>)}
            </div>
            {timeline.length === 0 && work.length === 0 ? <Empty title="چیزی برای نمایش نیست" hint="هنوز سابقه‌ای در این بخش ثبت نشده است." /> : (
              <ol className="space-y-3 text-sm">
                {work.map((w) => w.node)}
                {timeline.map((h: any) => (
                  <li key={h.id} className="border-s-2 border-brand-soft ps-3">
                    <p>{h.sentence}</p>
                    <p className="text-xs text-hint">{h.at_jalali} {h.actor_type !== "user" && <Badge>{({ api: "API", system: "سیستم", sync: "همگام‌سازی", automation: "اتوماسیون" } as Record<string, string>)[h.actor_type] ?? h.actor_type}</Badge>}</p>
                  </li>
                ))}
              </ol>
            )}
          </Card>
        </div>
      </div>
      <ContactForm entity={entity} open={edit} onClose={() => setEdit(false)} initial={p} onSaved={refresh} />
      <MergePicker entity={entity} open={mergeOpen} onClose={() => setMergeOpen(false)} self={id} />
      {person && <SurveyPicker open={surveyOpen} onClose={() => setSurveyOpen(false)} personId={id} />}
    </div>
  );
}

const ACT = "flex h-8 w-8 items-center justify-center rounded-md bg-ov transition hover:bg-brand-soft hover:text-brand";

function OpenItems({ entity, id }: { entity: Entity; id: string }) {
  const load = (kind: string) => api<any>("/items/query", { method: "POST", json: { kind, status: ["open"], size: 5, filter: { field: `${kind}.${entity}_id`, cmp: "in", value: [id] } } });
  const deals = useQuery({ queryKey: ["open-items", "deal", id], queryFn: () => load("deal") });
  const cases = useQuery({ queryKey: ["open-items", "case", id], queryFn: () => load("case") });
  return (
    <>
      {([["معاملات جاری", "deals", deals, "معامله‌ی بازی نیست."], ["کارت‌های جاری", "cases", cases, "کارت بازی نیست."]] as const).map(([title, path, q, none]) => (
        <Card key={path} title={q.data?.total ? `${title} (${faDigits(q.data.total)})` : title}>
          {q.isError ? <p className="text-sm text-hint">بارگیری نشد.</p> : !q.data ? <ListSkeleton rows={2} /> : q.data.items.length === 0 ? <p className="text-sm text-hint">{none}</p> :
            <div className="space-y-2">{q.data.items.map((x: any) => <Link key={x.id} href={`/${path}/${x.id}`} className="block rounded-lg border border-line p-3 text-sm transition hover:bg-ov">
              <div className="truncate font-bold">{x.title}</div>
              <div className="flex justify-between gap-2 text-xs text-hint"><span className="truncate">{x.stage}</span>{x.amount != null && <Num>{money(x.amount)}</Num>}</div></Link>)}</div>}
        </Card>
      ))}
    </>
  );
}

function SurveyPicker({ open, onClose, personId }: { open: boolean; onClose: () => void; personId: string }) {
  const surveys = useQuery<any[]>({ queryKey: ["surveys"], queryFn: () => api("/surveys"), enabled: open });
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const setToast = useFlash();
  async function pick(sid: string) {
    setBusy(true);
    try {
      const r = await api(`/surveys/${sid}/send`, { method: "POST", json: { person_id: personId } });
      setDone(r.sms_sent ? "لینک نظرسنجی پیامک شد" : `لینک ساخته شد: ${r.link}`);
    } catch (e) { setToast((e as ApiError).message); onClose(); } finally { setBusy(false); }
  }
  return (
    <Modal open={open} onClose={() => { setDone(null); onClose(); }} title="ارسال نظرسنجی">
      {done ? <p className="text-sm text-success">{done}</p> : (
        <div className="space-y-1">
          {(surveys.data ?? []).filter((s: any) => s.active).map((s: any) => (
            <Button key={s.id} variant="ghost" className="w-full justify-start" disabled={busy} onClick={() => pick(s.id)}>{s.name}</Button>
          ))}
          {surveys.data && surveys.data.filter((s: any) => s.active).length === 0 && <p className="text-sm text-hint">نظرسنجی فعالی تعریف نشده است.</p>}
        </div>
      )}
    </Modal>
  );
}

function MergePicker({ entity, open, onClose, self }: { entity: Entity; open: boolean; onClose: () => void; self: string }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const res = useQuery({ queryKey: ["merge-pick", entity, q], enabled: open && q.length >= 2,
    queryFn: () => api(entity === "person" ? "/people/query" : "/companies/query", { method: "POST", json: { q, size: 10 } }) });
  return (
    <Modal open={open} onClose={onClose} title="ادغام با رکورد دیگر">
      <Input autoFocus placeholder="نام یا شماره رکورد تکراری…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="جستجوی رکورد تکراری" />
      <div className="mt-2 space-y-1">
        {(res.data?.items ?? []).filter((x: any) => x.id && x.id !== self).map((x: any) => (
          <Button key={x.id} variant="ghost" className="w-full justify-start" onClick={() => router.push(`/merge?entity=${entity}&a=${self}&b=${x.id}`)}>
            {x.title} <span className="text-xs text-hint" dir="ltr">{faDigits(x.mobile)}</span>
          </Button>
        ))}
      </div>
    </Modal>
  );
}
