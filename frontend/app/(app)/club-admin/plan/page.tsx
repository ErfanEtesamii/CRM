"use client";
// The club plan in force: who is in each group, what puts a member on a tier, what they get and what is sent.
// Everything is read from the live programme, so an edit in the club settings shows up here.
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Ban, BookOpen, Building2, Coins, Download, Filter, Gift, Globe, ListChecks, Megaphone, MessageSquareText, Pencil, PhoneCall, Printer, Store, Tag, Target, UserSearch, Zap, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Badge, Button, Card, CardSkeleton, ConfirmDialog, Empty, ErrorState, Num, cn } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { Block, count, pressable, tierColor, tint } from "@/components/club/dashboard/shared";
import { PlanEditor, type EditPart } from "@/components/club/plan-editor";
import { FormModal, type FormSpec } from "@/components/club/plan-form";
import { PLAN_VERSION, Lines, lines, pointsForm, tierForm } from "@/components/club/plan-parts";

const SEGMENTS: { key: string; label: string; icon: LucideIcon; rule: string }[] = [
  { key: "b2b", label: "سازمانی", icon: Building2, rule: "دست‌کم یک خرید موفق سازمانی" },
  { key: "online", label: "اینترنتی", icon: Globe, rule: "خرید سازمانی ندارد و آخرین خریدش از سایت یا فروشگاه‌های اینترنتی است" },
  { key: "in_person", label: "حضوری", icon: Store, rule: "خرید سازمانی ندارد و آخرین خریدش حضوری است" },
];
const STATUS: Record<string, [string, "success" | "warning" | "neutral"]> = { active: ["فعال", "success"], paused: ["متوقف", "warning"], draft: ["پیش‌نویس، ارسال نمی‌شود", "neutral"] };

/** the settings the automation reads, said as sentences */
function actions(seg: string, s: any): string[] {
  const out: string[] = [];
  if (seg === "online") {
    if (s.online_next_percent) out.push(`بعد از خرید از سایت، کد ${faDigits(s.online_next_percent)}٪ برای خرید بعدی با ${faDigits(s.online_next_days ?? 7)} روز اعتبار`);
    if (s.second_purchase_multiplier > 1) out.push(`امتیاز خرید دوم ${faDigits(s.second_purchase_multiplier)} برابر`);
  }
  if (seg === "in_person") {
    if (s.thank_you_percent) out.push(`بعد از ثبت فروش حضوری، کد ${faDigits(s.thank_you_percent)}٪ با ${faDigits(s.thank_you_days ?? 10)} روز اعتبار`);
    for (const m of s.milestones ?? []) out.push(`خرید ${faDigits(m.orders)}ام حضوری: ${m.reward}`);
  }
  if (seg === "b2b" && s.b2b_follow_up_days != null) out.push(`${faDigits(s.b2b_follow_up_days)} روز بعد از خرید، کار «تماس رضایت سازمانی» برای مسئول معامله`);
  return out;
}

function Text({ label, children }: { label: string; children: string }) {
  return <div className="rounded-lg border border-line bg-card2 p-3"><div className="mb-1 text-xs text-hint">{label}</div><p className="whitespace-pre-line text-sm leading-7">{children}</p></div>;
}

export default function ClubPlan() {
  const [seg, setSeg] = useState("b2b");
  const [edit, setEdit] = useState<EditPart | null>(null);
  const qc = useQueryClient();
  const [form, setForm] = useState<FormSpec | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [applying, setApplying] = useState(false);
  const [failed, setFailed] = useState("");
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const program = useQuery<any>({ queryKey: ["club-program"], queryFn: () => api("/club/program") });
  const members = useQuery<any>({ queryKey: ["club-members", "plan"], queryFn: () => api("/club/members") });
  const campaigns = useQuery<any[]>({ queryKey: ["club-campaigns"], queryFn: () => api("/club/campaigns") });

  if (program.isError || members.isError) return <Card><ErrorState onRetry={() => { program.refetch(); members.refetch(); }} /></Card>;
  const p = program.data;
  if (!p || !members.data) return <CardSkeleton n={6} />;

  const s = p.settings ?? {};
  const current = SEGMENTS.find((x) => x.key === seg)!;
  const segCount = (k: string) => members.data.segments.find((x: any) => x.key === k)?.count ?? 0;
  const own = p.tiers.filter((t: any) => seg === "b2b" && t.segment === "b2b");
  const tiers: any[] = (own.length ? own : p.tiers.filter((t: any) => !t.segment)).slice().sort((a: any, b: any) => a.order - b.order);
  const shared = seg !== "b2b" || !own.length;           // online and in-person climb the same ladder
  const tierCount = (id: string) => members.data.tiers.find((x: any) => x.id === id)?.count ?? 0;
  const offers: string[] = s.offers?.[seg] ?? [];
  const auto = actions(seg, s);
  const camps = (campaigns.data ?? []).filter((c) => c.audience?.segments?.includes(seg));
  const welcome: string | undefined = s.welcome_messages?.[seg];

  const canEdit = !!me.data?.permissions?.includes("club.manage");
  const editButton = (part: EditPart, label: string) => canEdit ? <Button size="sm" variant="outline" onClick={() => setEdit(part)} aria-label={`ویرایش ${label}`}><Pencil size={14} aria-hidden /> ویرایش</Button> : undefined;

  const plan = s.plan ?? {};
  const mine = plan.segments?.[seg] ?? {};
  const refresh = () => { for (const k of ["club-program", "club-members", "club-campaigns", "club-dash"]) qc.invalidateQueries({ queryKey: [k] }); };
  const savePlan = async (patch: Record<string, unknown>) => { await api("/club/program", { method: "PUT", json: { settings: { plan: { ...plan, ...patch } } } }); };
  const saveSegment = (patch: Record<string, unknown>) => savePlan({ segments: { ...(plan.segments ?? {}), [seg]: { ...mine, ...patch } } });
  const open = (spec: FormSpec, label: string) => canEdit ? <Button size="sm" variant="outline" onClick={() => setForm(spec)} aria-label={`ویرایش ${label}`}><Pencil size={14} aria-hidden /> ویرایش</Button> : undefined;
  /** a card of the document that is one list, for everyone or for the chosen group */
  const listForm = (title: string, key: string, value: string[] | undefined, forSegment: boolean): FormSpec => ({
    title: forSegment ? `${title}، مشتریان ${current.label}` : title,
    fields: [{ key, label: "هر مورد در یک خط", type: "lines", value: (value ?? []).join("\n") }],
    save: (v) => (forSegment ? saveSegment : savePlan)({ [key]: lines(v[key]) }),
  });
  async function applyDocument() {
    setApplying(true); setFailed("");
    try { await api("/club/plan/apply", { method: "POST" }); refresh(); }
    catch (e) { setFailed(e instanceof Error ? e.message : "اعمال طرح انجام نشد"); }
    finally { setApplying(false); setConfirm(false); }
  }

  return (
    <div className="club space-y-4 xl:space-y-6">
      <PageHeader className="mb-0" title="طرح باشگاه" description="قواعدی که همین حالا روی باشگاه اعمال می‌شود."
        actions={<Button variant="outline" onClick={() => window.print()}><Printer size={16} aria-hidden /> چاپ</Button>} />

      {canEdit && (s.playbook_version ?? 0) < PLAN_VERSION && <div className="flex flex-wrap items-center gap-3 rounded-xl border border-accent bg-brand-soft p-4">
        <p className="min-w-0 flex-1 text-sm font-bold">محتوای سند «باشگاه مشتریان» هنوز کامل روی پنل اعمال نشده است.</p>
        <Button onClick={() => setConfirm(true)}><Download size={16} aria-hidden /> اعمال کل طرح</Button>
      </div>}
      {failed && <p role="alert" className="rounded-lg bg-danger-soft px-4 py-2 text-sm text-danger">{failed}</p>}

      <Block icon={Target} title="هدف‌ها" aside={open({ title: "هدف‌ها", fields: [
          { key: "goals", label: "هر هدف در یک خط", type: "lines", value: (plan.goals ?? []).join("\n") },
          { key: "statement", label: "بیانیه‌ی باشگاه", type: "text", value: plan.statement ?? "" },
        ], save: (v) => savePlan({ goals: lines(v.goals), statement: v.statement.trim() }) }, "هدف‌ها")}>
        {plan.statement && <p className="mb-3 rounded-lg bg-brand-soft px-3 py-2 text-sm font-bold">{plan.statement}</p>}
        <Lines items={plan.goals} row />
      </Block>

      <Block icon={Coins} title="قواعد امتیاز (همه‌ی گروه‌ها)" aside={open(pointsForm(p), "قواعد امتیاز")}>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {[["هر امتیاز با", money(p.earn_rate)], ["ارزش هر امتیاز", money(p.point_value_rials)], ["کمترین امتیاز قابل مصرف", `${count(p.min_redeem_points)} امتیاز`], ["اعتبار امتیاز", `${faDigits(p.expiry_months)} ماه`]].map(([l, v]) => (
            <div key={l} className="rounded-lg border border-line bg-card2 p-3"><dt className="text-xs text-hint">{l}</dt><dd className="mt-1 text-base font-bold"><Num>{v}</Num></dd></div>))}
        </dl>
      </Block>

      <div className="grid gap-3 sm:grid-cols-3" role="group" aria-label="گروه مشتری">
        {SEGMENTS.map((x) => { const on = x.key === seg; return (
          <button key={x.key} type="button" aria-pressed={on} onClick={() => setSeg(x.key)} className={cn("flex items-center gap-3 rounded-xl border p-4 text-start", pressable, on ? "border-accent bg-brand-soft" : "border-line bg-card")}>
            <span className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-lg", on ? "bg-accent text-on-accent" : "bg-ov8 text-hint")}><x.icon size={20} aria-hidden /></span>
            <span><span className="block text-sm font-bold">مشتریان {x.label}</span><span className="text-xs text-hint">{count(segCount(x.key))} عضو</span></span>
          </button>); })}
      </div>

      <Block icon={UserSearch} title={`شناخت مشتریان ${current.label}`} aside={open({ title: `شناخت مشتریان ${current.label}`, fields: [
          { key: "traits", label: "ویژگی‌ها (هر مورد در یک خط)", type: "lines", value: (mine.traits ?? []).join("\n") },
          { key: "approach", label: "رویکرد", type: "text", value: mine.approach ?? "" },
        ], save: (v) => saveSegment({ traits: lines(v.traits), approach: v.approach.trim() }) }, "شناخت مشتری")}>
        {mine.approach && <p className="mb-3 text-sm leading-7">{mine.approach}</p>}
        <Lines items={mine.traits} row />
      </Block>

      <Block icon={Filter} title={`فیلتر گروه و سطح‌های ${current.label}`}
        aside={<Link href={`/club-admin?segment=${seg}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand hover:underline">اعضای گروه<ArrowLeft size={14} aria-hidden /></Link>}>
        <p className="mb-3 rounded-lg bg-brand-soft px-3 py-2 text-sm"><b>عضو این گروه: </b>{current.rule}</p>
        <ol className="grid grid-cols-[repeat(auto-fit,minmax(14rem,1fr))] gap-4">
          {tiers.map((t, i) => { const c = tierColor(t, i); return (
            <li key={t.id} className="flex flex-col gap-2">
              <Link href={`/club-admin?segment=${seg}&tier=${t.id}`} className={cn("group flex flex-1 flex-col rounded-xl border border-line bg-card2 p-4", pressable)} style={{ borderTop: `3px solid ${c}` }}>
                <span className="flex items-center justify-between gap-2"><b className="text-sm">{t.name}</b><span className="rounded-full px-2.5 text-xs font-bold" style={{ background: tint(c, 18) }}>{count(tierCount(t.id))}{shared ? " عضو (هر دو گروه)" : " عضو"}</span></span>
                <span className="mt-3 text-xs text-hint">معیار ورود (۱۲ ماه اخیر)</span>
                <span className="text-sm">{t.min_spend_rials > 0 ? <>خرید دست‌کم <Num className="font-bold">{money(t.min_spend_rials)}</Num></> : i === 0 ? "سطح شروع" : "بدون حداقل مبلغ"}</span>
                {t.min_orders > 0 && i > 0 && <span className="text-sm">و دست‌کم <b>{faDigits(t.min_orders)}</b> سفارش</span>}
                {t.multiplier > 1 && <span className="text-sm">ضریب امتیاز <b>{faDigits(t.multiplier)}</b></span>}
                <span className="mt-auto flex items-center gap-1 pt-3 text-xs text-brand">دیدن اعضا<ArrowLeft size={13} aria-hidden className="transition group-hover:-translate-x-1" /></span>
              </Link>
              {canEdit && <Button size="sm" variant="ghost" onClick={() => setForm(tierForm(t))} aria-label={`ویرایش سطح ${t.name}`}><Pencil size={13} aria-hidden /> ویرایش سطح</Button>}
            </li>); })}
        </ol>
      </Block>

      {/* two columns that fill themselves: a short card never leaves a hole beside a long one */}
      <div className="gap-6 xl:columns-2 [&>*]:mb-4 xl:[&>*]:mb-6 [&>*]:break-inside-avoid">
        <Block icon={Gift} title="آفرها و مزایا" aside={editButton("offers", "آفرها")}>
          {offers.length === 0 ? <Empty title="آفری برای این گروه ثبت نشده است" /> :
            <ul className="flex flex-wrap gap-2">{offers.map((o) => <li key={o} className="rounded-full border border-line bg-card2 px-3 py-1 text-[13px]">{o}</li>)}</ul>}
        </Block>
        <Block icon={Zap} title="کارهای خودکار" aside={editButton("actions", "کارهای خودکار")}>
          {auto.length === 0 ? <Empty title="کار خودکاری تعریف نشده است" /> :
            <ul className="space-y-2">{auto.map((a) => <li key={a} className="rounded-lg border border-line bg-card2 px-3 py-2 text-sm">{a}</li>)}</ul>}
        </Block>
        <Block icon={MessageSquareText} title="متن‌ها" aside={editButton("texts", "متن‌ها")}>
          <div className="space-y-2">
            {welcome ? <Text label="پیام خوش‌آمدگویی">{welcome.replace("{{first_name}}", "[نام مشتری]").replace("{{member_no}}", "[شماره عضویت]")}</Text> : <Empty title="متن خوش‌آمدگویی ثبت نشده است" />}
            {seg === "b2b" && s.b2b_call_script && <Text label="متن تماس رضایت">{s.b2b_call_script}</Text>}
          </div>
        </Block>
        <Block icon={PhoneCall} title="برنامه‌ی پیگیری" aside={open(listForm("برنامه‌ی پیگیری", "follow_up", mine.follow_up, true), "پیگیری")}>
          <Lines items={mine.follow_up} />
        </Block>
        <Block icon={ListChecks} title="پیام‌هایی که باید ارسال شود" aside={open(listForm("پیام‌ها", "messages", mine.messages, true), "فهرست پیام‌ها")}>
          <Lines items={mine.messages} />
        </Block>
        <Block icon={Tag} title="نام‌های پیشنهادی سطح‌ها" aside={open(listForm("نام‌های پیشنهادی", "level_names", mine.level_names, true), "نام‌های پیشنهادی")}>
          <Lines items={mine.level_names} />
        </Block>
        <Block icon={Megaphone} title="کمپین‌ها" aside={<Link href="/settings/club" className="text-xs font-bold text-brand hover:underline">تنظیمات</Link>}>
          {camps.length === 0 ? <Empty title="کمپینی برای این گروه نیست" /> :
            <ul className="space-y-2">{camps.map((c) => { const [label, tone] = STATUS[c.status] ?? [c.status, "neutral"]; return (
              <li key={c.id} className="flex items-center justify-between gap-3 rounded-lg border border-line bg-card2 px-3 py-2 text-sm"><span>{c.name}</span><Badge tone={tone} dot>{label}</Badge></li>); })}</ul>}
        </Block>
        <Block icon={Ban} title="کارهایی که نباید انجام دهیم" aside={open(listForm("کارهایی که نباید انجام دهیم", "avoid", plan.avoid, false), "نبایدها")}>
          <Lines items={plan.avoid} />
        </Block>
        <Block icon={BookOpen} title="سرفصل‌های معرفی‌نامه‌ی سازمانی (PDF)" aside={open(listForm("سرفصل‌های معرفی‌نامه", "brochure", plan.brochure, false), "معرفی‌نامه")}>
          <Lines items={plan.brochure} />
        </Block>
      </div>

      {form && <FormModal spec={form} onClose={() => setForm(null)} onSaved={() => { setForm(null); refresh(); }} />}
      <ConfirmDialog open={confirm} onClose={() => setConfirm(false)} onConfirm={applyDocument} busy={applying} title="اعمال کل طرح" confirmLabel="اعمال شود"
        message="اگر قواعد امتیاز هنوز اعمال نشده باشد: هر ۱۰۰ هزار تومان ۱ امتیاز می‌شود، حداقل مصرف ۵ امتیاز، سطح‌های سازمانی ساخته و سطح همه‌ی اعضا دوباره حساب می‌شود، تخفیف دائمی سطح‌ها حذف می‌شود و بعد از خرید از سایت کد تخفیف پیامک می‌شود. متن‌هایی که خودتان نوشته‌اید بازنویسی نمی‌شوند." />

      {edit && <PlanEditor part={edit} segment={seg} segmentLabel={current.label} settings={s} onClose={() => setEdit(null)}
        onSaved={() => { setEdit(null); qc.invalidateQueries({ queryKey: ["club-program"] }); }} />}
    </div>
  );
}
