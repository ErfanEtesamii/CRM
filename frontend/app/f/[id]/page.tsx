"use client";
// Public web form (SPEC 12.1): honeypot + minimum-time anti-spam, UTM capture, offline queue (kept in localStorage, synced
// with the same client_id so a retry never creates a duplicate) and iframe-height messages for the embed snippet.
import { ListSkeleton } from "@/components/ui";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { pcall } from "@/lib/public";
import { toAsciiDigits } from "@/lib/fa";

const QKEY = "faraz.formq";
type Queued = { fid: string; client_id: string; values: Record<string, any>; elapsed_seconds: number; utm: Record<string, string>; referrer: string };
const readQ = (): Queued[] => { try { return JSON.parse(localStorage.getItem(QKEY) || "[]"); } catch { return []; } };
const writeQ = (q: Queued[]) => { try { localStorage.setItem(QKEY, JSON.stringify(q)); } catch { /* private mode */ } };

export default function PublicForm() {
  const { id } = useParams<{ id: string }>();
  const [def, setDef] = useState<any>(null);
  const [vals, setVals] = useState<Record<string, any>>({});
  const [hp, setHp] = useState("");
  const [state, setState] = useState<"edit" | "sending" | "done" | "queued">("edit");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(0);
  const t0 = useRef(Date.now());
  const root = useRef<HTMLElement>(null);

  const flush = useCallback(async () => {
    let q = readQ(); const keep: Queued[] = [];
    for (const it of q) {
      try { await pcall(`/forms-public/${it.fid}/submit`, { json: { values: it.values, client_id: it.client_id, elapsed_seconds: it.elapsed_seconds, utm: it.utm, referrer: it.referrer } }); }
      catch (e: any) { if (!e.status || e.status >= 500) keep.push(it); }      // network/5xx: try again later; 4xx: the data is wrong, drop it
    }
    writeQ(keep); setPending(keep.length);
  }, []);

  useEffect(() => { pcall(`/forms-public/${id}`).then(setDef).catch(() => setErr("این فرم پیدا نشد یا غیرفعال است")); setPending(readQ().length); flush(); }, [id, flush]);
  useEffect(() => { window.addEventListener("online", flush); return () => window.removeEventListener("online", flush); }, [flush]);
  useEffect(() => {                                                   // embedded in an iframe: tell the parent how tall we are
    const post = () => window.parent !== window && window.parent.postMessage({ type: "farazFormHeight", id, height: document.documentElement.scrollHeight }, "*");
    post(); const ro = new ResizeObserver(post); ro.observe(document.body); return () => ro.disconnect();
  }, [id]);

  if (err) return <main className="p-8 text-center text-sm">{err}</main>;
  if (!def) return <main className="mx-auto max-w-md p-8"><ListSkeleton rows={4} /></main>;
  if (state === "done" || state === "queued") return (
    <main className="mx-auto max-w-md p-8 text-center" data-testid="form-done">
      <p className="text-lg font-bold">{state === "done" ? def.success_message : "اینترنت قطع است؛ اطلاعات شما ذخیره شد و پس از اتصال خودکار ارسال می‌شود."}</p>
      <button className="mt-4 text-sm text-brand" onClick={() => { setVals({}); setState("edit"); t0.current = Date.now(); }}>ثبت یک مورد دیگر</button>
    </main>);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null); setState("sending");
    const p = new URLSearchParams(location.search); const utm: Record<string, string> = {};
    ["source", "medium", "campaign", "term", "content"].forEach((k) => { const v = p.get(`utm_${k}`); if (v) utm[k] = v; });
    const clean: Record<string, any> = {};
    for (const f of def.fields) if (vals[f.key] !== undefined) clean[f.key] = f.type === "phone" ? toAsciiDigits(String(vals[f.key])) : vals[f.key];
    const body = { fid: id, client_id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`, values: clean, elapsed_seconds: (Date.now() - t0.current) / 1000, utm, referrer: document.referrer };
    try {
      const r = await pcall(`/forms-public/${id}/submit`, { json: { ...body, website: hp } });
      setState("done"); if (r.redirect_url) setTimeout(() => (window.top ?? window).location.assign(r.redirect_url), 1200);
    } catch (e: any) {
      if (!e.status) { writeQ([...readQ(), body]); setPending(readQ().length); setState("queued"); }       // offline: queue and show the saved message
      else { setErr(e.message); setState("edit"); }
    }
  };
  return (
    <main ref={root} className="mx-auto max-w-lg p-4" data-testid="public-form">
      <h1 className="mb-3 text-xl font-bold">{def.name}</h1>
      {pending > 0 && <p className="mb-2 rounded bg-warning-soft p-2 text-xs text-warning">{pending} مورد منتظر ارسال است (پس از اتصال اینترنت خودکار می‌رود).</p>}
      <form onSubmit={submit} className="space-y-3">
        {def.honeypot && <input aria-hidden tabIndex={-1} autoComplete="off" name="website" value={hp} onChange={(e) => setHp(e.target.value)} style={{ position: "absolute", left: "-9999px", width: 1, height: 1 }} />}
        {def.fields.map((f: any) => (
          <div key={f.key}>
            <label className="mb-1 block text-sm" htmlFor={`f-${f.key}`}>{f.label}{f.required && <span className="text-danger"> *</span>}</label>
            {f.type === "textarea" ? <textarea id={`f-${f.key}`} rows={4} className="w-full rounded-lg border p-2 text-sm" value={vals[f.key] ?? ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} />
              : f.type === "select" ? <select id={`f-${f.key}`} className="w-full rounded-lg border p-2 text-sm" value={vals[f.key] ?? ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })}><option value="">انتخاب کنید…</option>{(f.options ?? []).map((o: string) => <option key={o}>{o}</option>)}</select>
              : f.type === "checkbox" ? <input id={`f-${f.key}`} type="checkbox" checked={!!vals[f.key]} onChange={(e) => setVals({ ...vals, [f.key]: e.target.checked })} />
              : <input id={`f-${f.key}`} dir={f.type === "phone" || f.type === "email" ? "ltr" : undefined} inputMode={f.type === "phone" ? "tel" : undefined} type={f.type === "email" ? "email" : "text"} className="w-full rounded-lg border p-2 text-sm" value={vals[f.key] ?? ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} />}
          </div>))}
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
        <button disabled={state === "sending"} className="w-full rounded-lg bg-accent px-4 py-2 font-medium text-on-accent disabled:opacity-50">{state === "sending" ? "در حال ارسال…" : "ارسال"}</button>
      </form>
    </main>);
}
