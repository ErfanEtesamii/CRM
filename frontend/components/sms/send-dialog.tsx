"use client";
// Send dialog (SPEC 7.3): line, recipients (people, groups, free numbers), template or text, schedule,
// preview of the first three rendered texts with parts, then send (direct) or send for approval (batch).
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { toAsciiDigits } from "@/lib/fa";
import { useSmsLines, useSmsTemplates } from "@/lib/sms";
import { Button, Input, JalaliDateInput, Label, Modal, Num, Select } from "@/components/ui";

type Pick = { id: string; title: string };

export default function SendDialog({ open, onClose, person, initialPeople, itemId, number }: { open: boolean; onClose: () => void; person?: Pick; initialPeople?: Pick[]; itemId?: string; number?: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const lines = useSmsLines();
  const tpls = useSmsTemplates();
  const groups = useQuery<any[]>({ queryKey: ["contact-groups"], queryFn: () => api("/contact-groups"), enabled: open });
  const [people, setPeople] = useState<Pick[]>(initialPeople ?? (person ? [person] : []));
  const [gids, setGids] = useState<string[]>([]);
  const [numbers, setNumbers] = useState(number ?? "");
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  const [lineId, setLineId] = useState("");
  const [tplId, setTplId] = useState("");
  const [body, setBody] = useState("");
  const [whenDate, setWhenDate] = useState("");
  const [whenTime, setWhenTime] = useState("09:00");
  const when = whenDate ? `${whenDate}T${whenTime || "09:00"}` : "";
  const [marketing, setMarketing] = useState(false);
  const [prev, setPrev] = useState<any>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (open && initialPeople) setPeople(initialPeople); else if (open && person) setPeople([person]); }, [open, person, initialPeople]);
  useEffect(() => { if (open && number) setNumbers(number); }, [open, number]);
  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return; }
    const t = setTimeout(() => api(`/search?q=${encodeURIComponent(q)}`).then((r) => setHits((r.person ?? []).slice(0, 6))).catch(() => setHits([])), 200);
    return () => clearTimeout(t);
  }, [q]);

  const numList = toAsciiDigits(numbers).split(/[\s,،;\n]+/).filter(Boolean);
  const payload = () => ({
    line_id: lineId || null, person_ids: people.map((p) => p.id), group_ids: gids, numbers: numList,
    body: tplId ? null : body, template_id: tplId || null, item_id: itemId ?? null, marketing,
    scheduled_at: when ? new Date(when).toISOString() : null, confirm_long: true,
  });
  const ready = (people.length || gids.length || numList.length) && (tplId || body.trim());
  useEffect(() => {
    if (!open || !ready) { setPrev(null); return; }
    const t = setTimeout(() => api("/sms/send/preview", { method: "POST", json: payload() }).then(setPrev).catch((e) => setPrev({ error: e instanceof ApiError ? e.message : "خطا" })), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, people, gids, numbers, tplId, body, lineId]);

  async function send() {
    setErr(""); setBusy(true);
    try {
      const r = await api("/sms/send", { method: "POST", json: payload() });
      qc.invalidateQueries({ queryKey: ["sms-messages"] }); qc.invalidateQueries({ queryKey: ["sms-counts"] });
      onClose();
      if (r.mode === "batch") router.push(`/sms/batches/${r.batch_id}`);
    } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); } finally { setBusy(false); }
  }

  return (
    <Modal open={open} onClose={onClose} title="ارسال پیامک">
      <div className="max-h-[75vh] space-y-3 overflow-y-auto pl-1">
        <div><Label>خط ارسال</Label>
          <Select aria-label="خط ارسال" value={lineId} onChange={(e) => setLineId(e.target.value)} className="w-full">
            <option value="">خط پیش‌فرض</option>
            {(lines.data?.items ?? []).filter((l) => l.active).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </Select></div>
        <div><Label>گیرندگان</Label>
          <div className="mb-1 flex flex-wrap gap-1">
            {people.map((p) => <button key={p.id} className="rounded-full bg-brand-soft px-2 py-0.5 text-xs text-brand" onClick={() => setPeople(people.filter((x) => x.id !== p.id))}>{p.title} ×</button>)}
            {gids.map((g) => <button key={g} className="rounded-full bg-ov px-2 py-0.5 text-xs" onClick={() => setGids(gids.filter((x) => x !== g))}>گروه: {groups.data?.find((x) => x.id === g)?.name} ×</button>)}
          </div>
          <Input aria-label="جستجوی گیرنده" placeholder="نام یا شماره…" value={q} onChange={(e) => setQ(e.target.value)} />
          {hits.length > 0 && <div className="mt-1 rounded-lg border bg-card p-1 text-sm ">
            {hits.map((h) => <button key={h.id} className="block w-full rounded px-2 py-1 text-right hover:bg-ov" onClick={() => { setPeople([...people.filter((p) => p.id !== h.id), { id: h.id, title: h.title }]); setQ(""); setHits([]); }}>{h.title} <span className="text-xs text-hint">{h.subtitle}</span></button>)}
          </div>}
          <div className="mt-2 grid gap-2 md:grid-cols-2">
            <Select aria-label="افزودن گروه" value="" onChange={(e) => e.target.value && setGids([...gids, e.target.value])}>
              <option value="">افزودن گروه مخاطبان…</option>
              {(groups.data ?? []).filter((g) => !gids.includes(g.id)).map((g) => <option key={g.id} value={g.id}>{g.name} ({g.count})</option>)}
            </Select>
            <Input aria-label="شماره‌های آزاد" dir="ltr" placeholder="09121234567, 0935…" value={numbers} onChange={(e) => setNumbers(e.target.value)} />
          </div></div>
        <div><Label>پیامک آماده</Label>
          <Select aria-label="پیامک آماده" value={tplId} onChange={(e) => setTplId(e.target.value)} className="w-full">
            <option value="">متن آزاد</option>
            {(tpls.data?.items ?? []).filter((t) => t.active).map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
          </Select></div>
        {!tplId && <div><Label>متن پیامک</Label>
          <textarea aria-label="متن پیامک" rows={4} value={body} onChange={(e) => setBody(e.target.value)} placeholder="می‌توانید از {{person.first_name}} استفاده کنید"
            className="w-full rounded-lg border border-line bg-card p-2 text-sm " /></div>}
        <div className="grid gap-2 md:grid-cols-2">
          <div><Label>زمان‌بندی (اختیاری)</Label><div className="flex gap-2"><JalaliDateInput ariaLabel="تاریخ ارسال" className="flex-1" clearable placeholder="الان" value={whenDate} onChange={setWhenDate} /><Input type="time" aria-label="ساعت ارسال" dir="ltr" className="w-28" value={whenTime} disabled={!whenDate} onChange={(e) => setWhenTime(e.target.value)} /></div></div>
          <label className="flex items-center gap-2 pt-6 text-sm"><input type="checkbox" checked={marketing} onChange={(e) => setMarketing(e.target.checked)} /> پیامک تبلیغاتی (رعایت لغو عضویت و ساعت سکوت)</label>
        </div>
        {prev && !prev.error && <div className="rounded-lg bg-card p-3 text-sm " data-testid="sms-preview">
          <p className="mb-2 font-medium"><Num>{prev.recipients}</Num> گیرنده<span className="mx-1 text-hint">|</span>هر پیامک <Num>{prev.parts_each}</Num> بخش<span className="mx-1 text-hint">|</span>جمع <Num>{prev.total_parts}</Num> بخش</p>
          {prev.samples.map((s: any, i: number) => <p key={i} className="mb-1 rounded bg-card p-2 ">{s.text} {s.missing.length > 0 && <span className="text-xs text-warning">(مقدار خالی: {s.missing.join("، ")})</span>}</p>)}
          {prev.needs_approval && <p className="mt-2 text-warning">تعداد از سقف {prev.threshold.toLocaleString("fa-IR")} بیشتر است؛ ابتدا دسته ساخته می‌شود و نیاز به تأیید دارد.</p>}
        </div>}
        {prev?.error && <p className="text-sm text-danger">{prev.error}</p>}
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>انصراف</Button>
        <Button onClick={send} disabled={!ready || busy}>{prev?.needs_approval ? "ساخت دسته برای بازبینی" : "ارسال"}</Button>
      </div>
    </Modal>
  );
}
