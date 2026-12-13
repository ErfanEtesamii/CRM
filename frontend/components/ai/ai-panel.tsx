"use client";
// AI assistant panel (SPEC 12.6): summary, next action, SMS draft. Suggestions only: nothing is saved or sent from here.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Sparkles } from "lucide-react";
import { Button } from "@/components/ui";

export function AiPanel({ itemId, personId }: { itemId?: string; personId?: string }) {
  const [out, setOut] = useState<{ title: string; body: string[] } | null>(null); const [err, setErr] = useState<string | null>(null); const [busy, setBusy] = useState(false);
  const st = useQuery<{ enabled: boolean }>({ queryKey: ["ai-status"], queryFn: () => api("/ai/status").catch(() => ({ enabled: false })), staleTime: 60_000 });
  if (!st.data?.enabled) return null;
  const ref = itemId ? { item_id: itemId } : { person_id: personId };
  const run = async (title: string, path: string, json: any, pick: (r: any) => string[]) => { setBusy(true); setErr(null); try { setOut({ title, body: pick(await api(`/ai/${path}`, { method: "POST", json })) }); } catch (e: any) { setOut(null); setErr(e.message); } finally { setBusy(false); } };
  return (
    <div className="space-y-2 rounded-xl bg-brand-soft px-4 py-3 text-sm" data-testid="ai-panel"><div className="flex flex-wrap items-center gap-2"><b className="flex items-center gap-1.5 text-brand"><Sparkles size={16} aria-hidden />دستیار هوشمند</b>
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => run("خلاصه", "summarize", ref, (r) => r.bullets)}>خلاصه‌ی سابقه</Button>
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => run("اقدام بعدی", "next-action", ref, (r) => [r.action, r.reason])}>اقدام بعدی پیشنهادی</Button>
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => run("پیش‌نویس پیامک", "draft", { ...ref, kind: "sms", instruction: "پیگیری" }, (r) => [r.text])}>پیش‌نویس پیامک</Button></div>
      {err && <p role="alert" className="text-danger">{err}</p>}
      {out && <div><p className="text-xs text-hint">{out.title} (پیشنهاد هوش مصنوعی؛ قبل از استفاده بررسی کنید)</p><ul className="list-disc space-y-1 pr-5">{out.body.map((b, i) => <li key={i}>{b}</li>)}</ul></div>}</div>);
}
