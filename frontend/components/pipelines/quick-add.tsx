"use client";
// «افزودن سریع معامله» (SPEC 4.2.2): title, person search-or-create, amount — at the top of the first column.
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { toAsciiDigits } from "@/lib/fa";
import { Button, Input } from "@/components/ui";
import { KIND, type Kind } from "@/lib/pipelines";

export default function QuickAdd({ kind, pipelineId, stageId, onDone, startOpen }: { kind: Kind; pipelineId: string; stageId?: string; onDone: () => void; startOpen?: boolean }) {
  const [open, setOpen] = useState(!!startOpen);
  const [title, setTitle] = useState("");
  const [q, setQ] = useState("");
  const [person, setPerson] = useState<{ id: string; title: string } | null>(null);
  const [mobile, setMobile] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  const [amount, setAmount] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (person || q.trim().length < 2) return setHits([]);
    const t = setTimeout(() => api("/people/query", { method: "POST", json: { q, size: 5 } }).then((r) => setHits(r.items.filter((x: any) => x.id))).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q, person]);
  const reset = () => { setTitle(""); setQ(""); setPerson(null); setMobile(""); setAmount(""); setErr(""); };
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      await api("/items", {
        method: "POST", json: {
          kind, title, pipeline_id: pipelineId, stage_id: stageId,
          person_id: person?.id, new_person: !person && q.trim() ? { name: q.trim(), mobile: toAsciiDigits(mobile) || null } : undefined,
          amount: kind === "deal" && amount ? Number(toAsciiDigits(amount).replace(/[^\d]/g, "")) : undefined,
        },
      });
      reset();
      setOpen(false);
      onDone();
    } catch (e) { setErr((e as ApiError).message); }
    setBusy(false);
  }
  if (!open) return <button onClick={() => setOpen(true)} className="w-full rounded-lg border border-dashed border-stone-300 p-2 text-sm text-stone-500 hover:border-brand hover:text-brand">+ {KIND[kind].quick}</button>;
  return (
    <form onSubmit={save} className="space-y-2 rounded-lg border border-brand/40 bg-white p-2 text-sm dark:bg-stone-900" aria-label={KIND[kind].quick}>
      <Input autoFocus required placeholder="عنوان" value={title} onChange={(e) => setTitle(e.target.value)} aria-label="عنوان" />
      <div className="relative">
        <Input placeholder="شخص (جستجو یا ایجاد)" value={person ? person.title : q} aria-label="شخص"
          onChange={(e) => { setPerson(null); setQ(e.target.value); }} />
        {hits.length > 0 && (
          <ul className="absolute z-10 mt-1 w-full rounded-lg border bg-white shadow dark:bg-stone-900" role="listbox">
            {hits.map((h) => (
              <li key={h.id}><button type="button" className="w-full p-2 text-right hover:bg-stone-100" onClick={() => { setPerson(h); setHits([]); }}>
                {h.title} <span className="text-xs text-stone-400">{h.mobile}</span></button></li>
            ))}
          </ul>
        )}
      </div>
      {!person && q.trim().length > 1 && <Input placeholder="موبایل شخص جدید" value={mobile} onChange={(e) => setMobile(e.target.value)} aria-label="موبایل" inputMode="tel" />}
      {kind === "deal" && <Input placeholder="مبلغ (ریال)" value={amount} onChange={(e) => setAmount(e.target.value)} aria-label="مبلغ" inputMode="numeric" />}
      {err && <p className="text-xs text-red-600" role="alert">{err}</p>}
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>ذخیره</Button>
        <Button type="button" variant="ghost" onClick={() => { reset(); setOpen(false); if (startOpen) onDone(); }}>انصراف</Button>
      </div>
    </form>
  );
}
