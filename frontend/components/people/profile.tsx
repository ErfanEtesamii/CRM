"use client";
// Person / company profile (SPEC 3.2 screens 2-3): info column on the right, work area on the left.
import { Fragment, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Mail, MessageSquare, MoreVertical, Phone, Send, Star } from "lucide-react";
import CallButton from "@/components/acquisition/call-button";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Empty, Input, Modal, Select, ListSkeleton, useFlash } from "@/components/ui";
import MemberCard from "@/components/club/member-card";
import SendDialog from "@/components/sms/send-dialog";
import ContactForm from "@/components/people/contact-form";
import RecordWork, { useRecordTimeline, workEntries } from "@/components/activities/record-work";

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
  const work = workEntries(tl.data, tab, () => qc.invalidateQueries({ queryKey: ["timeline", `${entity}_id=${id}`] }))
    .sort((x, y) => (y.at > x.at ? 1 : -1));

  return (
    <div className="grid gap-4 lg:grid-cols-[22rem_minmax(0,1fr)]">
      {entity === "person" && <SendDialog open={!!smsTo} onClose={() => setSmsTo(null)} number={smsTo ?? undefined} />}
      {/* right column: info */}
      <div className="space-y-4">
        <Card className="space-y-3">
          <div className="flex items-start gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-soft text-lg font-bold text-brand" aria-hidden>{title?.[0]}</div>
            <div className="flex-1">
              <h1 className="text-lg font-bold">{title} {p.vip && <Star size={14} className="inline text-warning" aria-label="VIP" />}</h1>
              {p.job_title && <p className="text-sm text-hint">{p.job_title}</p>}
              {p.system && <Badge tone="amber">رکورد سیستمی</Badge>}
            </div>
            <div className="relative">
              <Button variant="ghost" aria-label="منو" onClick={() => setMenu((m) => !m)}><MoreVertical size={18} /></Button>
              {menu && (
                <div className="absolute left-0 z-20 w-40 rounded-lg border bg-card p-1 text-sm shadow " onMouseLeave={() => setMenu(false)}>
                  <button className="w-full rounded p-2 text-right hover:bg-ov" onClick={() => { togglePin(); setMenu(false); }}>{p.pinned ? "حذف پین" : "پین"}</button>
                  <button className="w-full rounded p-2 text-right hover:bg-ov" onClick={() => { setEdit(true); setMenu(false); }}>ویرایش</button>
                  {entity === "person" && <button className="w-full rounded p-2 text-right hover:bg-ov" onClick={() => { setSurveyOpen(true); setMenu(false); }}>ارسال نظرسنجی</button>}
                  <button className="w-full rounded p-2 text-right hover:bg-ov" onClick={() => { setMergeOpen(true); setMenu(false); }}>ادغام با…</button>
                  <button className="w-full rounded p-2 text-right text-danger hover:bg-danger-soft" onClick={remove}>حذف</button>
                </div>
              )}
            </div>
          </div>
          <label className="block text-sm">مسئول
            <Select value={p.owner_id ?? ""} onChange={(e) => patch({ owner_id: e.target.value || null })} aria-label="مسئول">
              <option value="">—</option>
              {(users.data ?? []).filter((u: any) => u.is_active || u.id === p.owner_id).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
            </Select>
          </label>
          <label className="block text-sm">پیگیری دوره‌ای
            <Select value={p.followup.period ?? ""} onChange={(e) => followup(e.target.value)} aria-label="پیگیری دوره‌ای">
              {PERIODS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </Select>
            {p.followup.next_due_jalali && <span className="text-xs text-hint">پیگیری بعدی: {p.followup.next_due_jalali}</span>}
          </label>
        </Card>

        <Card className="space-y-2 text-sm">
          <h2 className="font-medium">اطلاعات تماس</h2>
          {p.phones.map((ph: any) => (
            <div key={ph.id} className="flex items-center gap-1">
              <span className="w-14 text-hint">{ph.kind_label}</span>
              <span dir="ltr" className="flex-1 text-left">{faDigits(ph.number)}</span>
              {ph.is_shared && <Badge tone="amber">مشترک</Badge>}
              {ph.sms_opt_out && <Badge tone="red">لغو پیامک</Badge>}
              <CallButton number={ph.number_norm} />
              <button onClick={() => copy(ph.number_norm)} aria-label="کپی" className="p-1 hover:text-brand"><Copy size={15} /></button>
              <button type="button" onClick={() => setSmsTo(ph.number_norm)} aria-label="پیامک" className="p-1 hover:text-brand"><MessageSquare size={15} /></button>
              <a href={`https://wa.me/${intl(ph.number_norm)}`} target="_blank" rel="noreferrer" aria-label="واتس‌اپ" className="p-1 text-xs hover:text-brand">WA</a>
              <a href={`https://t.me/+${intl(ph.number_norm)}`} target="_blank" rel="noreferrer" aria-label="تلگرام" className="p-1 hover:text-brand"><Send size={15} /></a>
            </div>
          ))}
          {p.emails.map((e: string) => <p key={e} className="flex items-center gap-2"><Mail size={14} /><a dir="ltr" href={`mailto:${e}`}>{e}</a></p>)}
          {p.addresses.map((a: any) => (
            <p key={a.id} className="text-hint">{[a.province, a.city, a.address_line].filter(Boolean).join("، ")}
              {a.postal_code && <span> — کد پستی <span dir="ltr">{faDigits(a.postal_code)}</span></span>}</p>
          ))}
          <dl className="grid grid-cols-2 gap-1 pt-2 text-xs">
            <dt className="text-hint">کد اتوماتیک</dt><dd>{faDigits(p.auto_code)}</dd>
            <dt className="text-hint">کد دستی</dt><dd>{p.manual_code ? faDigits(p.manual_code) : "—"}</dd>
            {entity === "person" && <><dt className="text-hint">تاریخ تولد</dt><dd>{p.birthday_jalali ?? "—"}</dd></>}
            {entity === "person" && p.name_raw && <><dt className="text-hint">نام در فروشگاه</dt><dd dir="ltr" className="text-right">{p.name_raw}</dd></>}
            {entity === "company" && <><dt className="text-hint">شناسه ملی</dt><dd>{faDigits(p.national_id) || "—"}</dd>
              <dt className="text-hint">کد اقتصادی</dt><dd>{faDigits(p.economic_code) || "—"}</dd>
              <dt className="text-hint">صنعت</dt><dd>{p.industry ?? "—"}</dd></>}
            <dt className="text-hint">ایجادکننده</dt><dd>{p.created_by ?? "سیستم"}</dd>
            <dt className="text-hint">تاریخ ثبت</dt><dd>{jDate(p.created_at)}</dd>
          </dl>
          {p.groups.length > 0 && <div className="flex flex-wrap gap-1">{p.groups.map((g: any) => <Badge key={g.id} tone="brand">{g.name}</Badge>)}</div>}
        </Card>

        {p.custom_defs.length > 0 && (
          <Card className="text-sm"><h2 className="mb-2 font-medium">فیلدهای اضافه</h2>
            <dl className="grid grid-cols-2 gap-1">{p.custom_defs.map((cd: any) => <Fragment key={cd.id}><dt className="text-hint">{cd.label}</dt><dd>{String(p.custom[cd.id] ?? "—")}</dd></Fragment>)}</dl>
          </Card>
        )}

        {entity === "person" ? (
          <>
            {p.companies.length > 0 && <Card className="text-sm"><h2 className="mb-2 font-medium">شرکت‌ها</h2>
              {p.companies.map((c: any) => <p key={c.id}><Link className="text-brand" href={`/companies/${c.id}`}>{c.name}</Link>{c.role && <span className="text-hint"> — {c.role}</span>}</p>)}</Card>}
            <Card className="text-sm">
              <h2 className="mb-2 font-medium">نمایه مشتری</h2>
              <dl className="grid grid-cols-2 gap-1">
                <dt className="text-hint">ارزش طول عمر</dt><dd>{money(p.stats.ltv)}</dd>
                <dt className="text-hint">تعداد خرید</dt><dd>{faDigits(p.stats.orders_count)}</dd>
                <dt className="text-hint">میانگین سفارش</dt><dd>{money(p.stats.avg_order)}</dd>
                <dt className="text-hint">آخرین خرید</dt><dd>{p.stats.last_purchase_at ? jDate(p.stats.last_purchase_at) : "—"}</dd>
                <dt className="text-hint">کانال‌ها</dt><dd>{p.stats.channels.join("، ") || "—"}</dd>
                <dt className="text-hint">سگمنت</dt><dd>{p.stats.rfm_segment ?? "—"}</dd>
              </dl>
            </Card>
            <MemberCard personId={p.id} />
          </>
        ) : (
          <Card className="text-sm"><h2 className="mb-2 font-medium">اشخاص این شرکت</h2>
            {p.people.length === 0 ? <p className="text-hint">هنوز کسی به این شرکت وصل نشده است.</p> :
              p.people.map((x: any, i: number) => x.masked ? <p key={i} className="text-hint">{x.name} (پنهان)</p> :
                <p key={x.id}><Link className="text-brand" href={`/people/${x.id}`}>{x.name}</Link>{x.role && <span className="text-hint"> — {x.role}</span>}</p>)}
          </Card>
        )}
        <Card className="text-sm"><h2 className="mb-1 font-medium">معاملات جاری</h2><p className="text-hint">معامله‌ای ثبت نشده است.</p>
          <h2 className="mb-1 mt-3 font-medium">کارت‌های جاری</h2><p className="text-hint">کارتی ثبت نشده است.</p></Card>
      </div>

      {/* left column: work area */}
      <div className="space-y-4">
        <RecordWork param={`${entity}_id=${id}`} noteTarget={{ [`${entity}_id`]: id }}
          links={entity === "person" ? { person: { id, title } } : { company: { id, title } }} />
        <Card>
          <div className="mb-3 flex flex-wrap gap-1" role="tablist">
            {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
              className={`rounded-full px-3 py-1 text-sm ${tab === k ? "bg-accent text-on-accent" : "bg-ov "}`}>{l}</button>)}
          </div>
          {timeline.length === 0 && work.length === 0 ? <Empty title="چیزی برای نمایش نیست" hint="هنوز سابقه‌ای در این بخش ثبت نشده است." /> : (
            <ol className="space-y-2 text-sm">
              {work.map((w) => w.node)}
              {timeline.map((h: any) => (
                <li key={h.id} className="border-r-2 border-brand-soft pr-3">
                  <p>{h.sentence}</p>
                  <p className="text-xs text-hint">{h.at_jalali} {h.actor_type !== "user" && <Badge>{({ api: "API", system: "سیستم", sync: "همگام‌سازی", automation: "اتوماسیون" } as Record<string, string>)[h.actor_type] ?? h.actor_type}</Badge>}</p>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
      <ContactForm entity={entity} open={edit} onClose={() => setEdit(false)} initial={p} onSaved={refresh} />
      <MergePicker entity={entity} open={mergeOpen} onClose={() => setMergeOpen(false)} self={id} />
      {entity === "person" && <SurveyPicker open={surveyOpen} onClose={() => setSurveyOpen(false)} personId={id} />}
    </div>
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
