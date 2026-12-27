"use client";
// Shared info-row editing primitives, reused across the deal/case detail page and (via InfoPanel) the
// person/company profile: one label+value row, and the click-to-edit / click-to-expand patterns.
import { useEffect, useState, type ReactNode } from "react";
import { Pencil } from "lucide-react";
import { Button, Input } from "@/components/ui";

/** A right-column card with a tinted title bar; no overflow clipping, so picker drop-downs stay visible. */
export function PanelCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border bg-card text-sm">
      <h2 className="rounded-t-xl border-b border-ov12 bg-brand-soft px-3 py-2 font-bold">{title}</h2>
      <div className="space-y-2 p-3">{children}</div>
    </section>
  );
}

export const BOX = "rounded-lg border border-ov12 bg-ov4 p-2.5";

export function Field({ label, children }: { label: ReactNode; children: ReactNode }) {
  return <div className={BOX}><p className="mb-1 flex items-center gap-1 text-xs font-bold text-hint">{label}</p>{children}</div>;
}

export function Inline({ value, raw, onSave, placeholder }: { value: string; raw: any; onSave: (v: string) => Promise<boolean> | void; placeholder?: string }) {
  const [edit, setEdit] = useState(false);
  const [v, setV] = useState(String(raw ?? ""));
  useEffect(() => setV(String(raw ?? "")), [raw]);
  if (!edit) return <button className="text-right hover:text-brand" onClick={() => setEdit(true)}>{value || "—"} <Pencil size={11} className="inline text-hint" aria-hidden /></button>;
  return (
    <form className="flex gap-1" onSubmit={async (e) => { e.preventDefault(); await onSave(v); setEdit(false); }}>
      <Input value={v} onChange={(e) => setV(e.target.value)} autoFocus placeholder={placeholder} className="py-1" />
      <Button type="submit" className="py-1">✓</Button>
    </form>
  );
}

export function Description({ text, onSave }: { text: string | null; onSave: (v: string) => void }) {
  const [more, setMore] = useState(false);
  const [edit, setEdit] = useState(false);
  if (edit) return (
    <form onSubmit={(e) => { e.preventDefault(); onSave(String(new FormData(e.currentTarget).get("d") ?? "")); setEdit(false); }}>
      <textarea name="d" defaultValue={text ?? ""} rows={4} className="w-full rounded-lg border p-2" aria-label="توضیحات" />
      <Button type="submit">ذخیره</Button>
    </form>
  );
  const long = (text ?? "").length > 140;
  return (
    <div>
      <p className="whitespace-pre-line">{text ? (more || !long ? text : text.slice(0, 140) + "…") : "—"}</p>
      <div className="flex gap-3 text-xs">
        {long && <button className="text-brand" onClick={() => setMore((m) => !m)}>{more ? "کمتر" : "بیشتر"}</button>}
        <button className="text-brand" onClick={() => setEdit(true)}>ویرایش</button>
      </div>
    </div>
  );
}
