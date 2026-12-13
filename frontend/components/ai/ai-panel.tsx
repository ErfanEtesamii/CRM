"use client";
// AI assistant (SPEC 12.6): a single ghost button with a menu (خلاصه / اقدام بعدی / پیش‌نویس پیامک).
// Suggestions only: nothing is saved or sent from here.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Sparkles } from "lucide-react";
import { Button, Menu, MenuItem, Modal } from "@/components/ui";

export function AiPanel({ itemId, personId }: { itemId?: string; personId?: string }) {
  const [out, setOut] = useState<{ title: string; body: string[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const st = useQuery<{ enabled: boolean }>({ queryKey: ["ai-status"], queryFn: () => api("/ai/status").catch(() => ({ enabled: false })), staleTime: 60_000 });
  if (!st.data?.enabled) return null;
  const ref = itemId ? { item_id: itemId } : { person_id: personId };
  const run = async (title: string, path: string, json: any, pick: (r: any) => string[]) => {
    setBusy(true); setErr(null); setOut(null);
    try { setOut({ title, body: pick(await api(`/ai/${path}`, { method: "POST", json })) }); }
    catch (e: any) { setErr(e.message); }
    finally { setBusy(false); }
  };
  return (
    <>
      <Menu trigger={<span className="flex items-center gap-1 px-2 py-1.5 text-sm text-hint hover:text-brand"><Sparkles size={15} aria-hidden /> دستیار</span>} align="end">
        <MenuItem onClick={() => run("خلاصه سابقه", "summarize", ref, (r) => r.bullets)}>خلاصه</MenuItem>
        <MenuItem onClick={() => run("اقدام بعدی پیشنهادی", "next-action", ref, (r) => [r.action, r.reason])}>اقدام بعدی</MenuItem>
        <MenuItem onClick={() => run("پیش‌نویس پیامک", "draft", { ...ref, kind: "sms", instruction: "پیگیری" }, (r) => [r.text])}>پیش‌نویس پیامک</MenuItem>
      </Menu>
      <Modal open={busy || !!out || !!err} onClose={() => { setOut(null); setErr(null); }} title={out?.title ?? "دستیار هوشمند"}>
        {busy && <p className="text-sm text-hint">در حال آماده‌سازی…</p>}
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
        {out && <div className="text-sm">
          <p className="mb-2 text-xs text-hint">پیشنهاد هوش مصنوعی؛ قبل از استفاده بررسی کنید.</p>
          <ul className="list-disc space-y-1 pr-5">{out.body.map((b, i) => <li key={i}>{b}</li>)}</ul>
        </div>}
      </Modal>
    </>
  );
}
