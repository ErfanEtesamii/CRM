"use client";
// The "info" card: tags, probability/close date/amount (deals), owner, description, health, source and referrer.
import { Flag, Scale, X } from "lucide-react";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { jDate, jalaliToIso } from "@/lib/jalali";
import { Badge, Select } from "@/components/ui";
import { HealthIcons } from "@/components/pipelines/item-card";
import { BOX, Field, Inline, Description, PanelCard } from "./field";
import { PersonPicker } from "./pickers";

const PAY_TONE: Record<string, "red" | "amber" | "green"> = { unpaid: "red", partial: "amber", paid: "green" };

export default function InfoPanel({ it, kind, tags, sources, users, patch, onOpenLines }: {
  it: any; kind: "deal" | "case"; tags: any[]; sources: any[]; users: any[];
  patch: (data: any) => void; onOpenLines: () => void;
}) {
  return (
    <PanelCard title={kind === "deal" ? "اطلاعات معامله" : "اطلاعات کارت"}>
      <div className={BOX}>
        <p className="mb-1 text-xs font-bold text-hint">برچسب‌ها</p>
        <div className="flex flex-wrap items-center gap-1">
          {it.tags.map((t: any) => (
            <span key={t.id} className="flex items-center gap-1 rounded-full px-2 py-0.5 text-xs text-on-solid" style={{ background: t.color }}>
              {t.name}<button aria-label={`حذف ${t.name}`} onClick={() => patch({ tags: it.tags.filter((x: any) => x.id !== t.id).map((x: any) => x.id) })}><X size={10} /></button>
            </span>
          ))}
          <Select className="py-0.5 text-xs" value="" aria-label="افزودن برچسب" onChange={(e) => e.target.value && patch({ tags: [...it.tags.map((x: any) => x.id), e.target.value] })}>
            <option value="">+ برچسب</option>
            {tags.filter((t) => !it.tags.some((x: any) => x.id === t.id)).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </Select>
        </div>
      </div>
      {kind === "deal" && <>
        {it.pipeline.use_probability && (
          <Field label={<><Scale size={14} aria-hidden /> احتمال موفقیت</>}>
            <Inline value={it.probability === null ? "" : faDigits(it.probability) + "٪"} raw={it.probability ?? ""} onSave={(v) => patch({ probability: v === "" ? null : Number(toAsciiDigits(String(v))) })} />
          </Field>
        )}
        <Field label={<><Flag size={14} aria-hidden /> تاریخ احتمالی بستن</>}>
          <Inline value={jDate(it.expected_close_date)} raw={it.expected_close_date ? jDate(it.expected_close_date) : ""} placeholder="۱۴۰۵/۱۰/۳۰"
            onSave={(v) => patch({ expected_close_date: v ? jalaliToIso(toAsciiDigits(String(v))) : null })} />
        </Field>
        <Field label="مبلغ">
          <div className="flex flex-wrap items-center gap-2">
            <Inline value={it.amount === null ? "—" : money(it.amount)} raw={it.amount ?? ""} onSave={(v) => patch({ amount: Number(toAsciiDigits(String(v)).replace(/[^\d]/g, "")) })} />
            {it.amount_differs && <span className="text-warning" title={`با جمع محصولات (${money(it.lines_total)}) فرق دارد`}>⚠</span>}
            <Badge tone={PAY_TONE[it.payment_status]}>{it.payment_statuses[it.payment_status]}</Badge>
          </div>
          <button className="text-xs text-brand" onClick={onOpenLines}>{faDigits(it.lines_count)} محصول (ویرایش)</button>
        </Field>
      </>}
      <Field label="مسئول">
        <Select className="w-full" value={it.owner_id ?? ""} disabled={!it.can.edit} aria-label="مسئول" onChange={(e) => patch({ owner_id: e.target.value || null })}>
          {users.filter((u) => u.is_active || u.id === it.owner_id).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
        </Select>
      </Field>
      <Field label="توضیحات"><Description text={it.description} onSave={(v) => patch({ description: v })} /></Field>
      <div className="flex items-center gap-2 text-xs text-hint"><HealthIcons h={it.health} /> {it.health.no_next && "فعالیت بعدی ندارد"}</div>
      <Field label="شیوه آشنایی">
        <Select className="w-full" value={it.source_id ?? ""} aria-label="شیوه آشنایی" onChange={(e) => patch({ source_id: e.target.value || null })}>
          <option value="">—</option>
          {sources.filter((s) => !s.archived || s.id === it.source_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
      </Field>
      <Field label="معرف">{it.referrer ? <span className="flex items-center gap-2">{it.referrer}<button aria-label="حذف معرف" onClick={() => patch({ referrer_person_id: null })}><X size={12} /></button></span>
        : <PersonPicker onPick={(pid) => patch({ referrer_person_id: pid })} />}</Field>
    </PanelCard>
  );
}
