"use client";
// Merge screen (SPEC 3.2 screen 4): two records side by side, a radio per differing field,
// preview of what moves, confirm.
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeftRight } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Button, Card, Empty } from "@/components/ui";

function Merge() {
  const sp = useSearchParams();
  const router = useRouter();
  const entity = sp.get("entity") === "company" ? "company" : "person";
  const [ids, setIds] = useState<[string, string]>([sp.get("a") ?? "", sp.get("b") ?? ""]);
  const [choices, setChoices] = useState<Record<string, "a" | "b">>({});
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const pv = useQuery({ queryKey: ["merge", entity, ids], enabled: !!ids[0] && !!ids[1],
    queryFn: () => api(`/merge/preview?entity=${entity}&a=${ids[0]}&b=${ids[1]}`) });
  useEffect(() => setChoices({}), [ids]);
  if (pv.error) return <Empty title="ادغام ممکن نیست" hint={(pv.error as Error).message} />;
  const d = pv.data;
  if (!d) return <p className="text-sm text-stone-500">در حال بارگذاری…</p>;
  const survivor = d.a, loser = d.b;
  const moves = Object.values(d.moves_from_b).filter((m: any) => m.count > 0) as any[];

  async function confirmMerge() {
    if (!confirm(`«${loser.title}» در «${survivor.title}» ادغام و حذف شود؟ این کار برگشت‌پذیر نیست.`)) return;
    setBusy(true); setErr("");
    const ch: Record<string, string> = {};
    for (const [f, side] of Object.entries(choices)) if (side === "b") ch[f] = "loser";
    try {
      await api("/merge", { method: "POST", json: { entity, survivor_id: survivor.id, loser_id: loser.id, choices: ch } });
      router.push(`${entity === "person" ? "/people" : "/companies"}/${survivor.id}`);
    } catch (e) { setErr((e as ApiError).message); setBusy(false); }
  }

  const side = (x: any, label: string) => (
    <Card className="space-y-1 text-sm">
      <p className="text-xs text-stone-500">{label}</p>
      <p className="font-bold">{x.title} <span className="text-xs font-normal text-stone-500">کد {faDigits(x.auto_code)}</span></p>
      {x.system && <Badge tone="amber">رکورد سیستمی</Badge>}
      {x.phones.map((p: any) => <p key={p.id} dir="ltr" className="text-right">{faDigits(p.number)}</p>)}
      {x.emails.map((e: string) => <p key={e} dir="ltr" className="text-right">{e}</p>)}
      {x.addresses.map((a: any) => <p key={a.id}>{[a.city, a.address_line].filter(Boolean).join("، ")}</p>)}
    </Card>
  );

  return (
    <div className="max-w-4xl space-y-4">
      <h1 className="text-xl font-bold">ادغام {entity === "person" ? "اشخاص" : "شرکت‌ها"}</h1>
      <div className="grid grid-cols-[1fr_auto_1fr] items-start gap-3">
        {side(survivor, "می‌ماند (رکورد اصلی)")}
        <Button variant="ghost" aria-label="جابه‌جا کردن" onClick={() => setIds([ids[1], ids[0]])}><ArrowLeftRight size={18} /></Button>
        {side(loser, "ادغام و حذف می‌شود")}
      </div>
      <Card className="p-0">
        <table className="w-full text-sm">
          <thead className="bg-stone-50 text-stone-500 dark:bg-stone-800"><tr><th className="p-2 text-right">فیلد</th><th className="p-2 text-right">رکورد اصلی</th><th className="p-2 text-right">رکورد دوم</th></tr></thead>
          <tbody>
            {d.fields.filter((f: any) => f.a !== null || f.b !== null).map((f: any) => (
              <tr key={f.field} className="border-t">
                <td className="p-2 text-stone-500">{f.label}</td>
                {(["a", "b"] as const).map((s) => (
                  <td key={s} className="p-2">
                    {f.differs && f[s] !== null ? (
                      <label className="flex items-center gap-2"><input type="radio" name={f.field}
                        checked={(choices[f.field] ?? (f.a !== null ? "a" : "b")) === s} onChange={() => setChoices({ ...choices, [f.field]: s })} />
                        {String(f[`${s}_display`])}</label>
                    ) : <span>{f[`${s}_display`] === null ? "—" : String(f[`${s}_display`])}</span>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card className="text-sm">
        <h2 className="mb-1 font-medium">آنچه به رکورد اصلی منتقل می‌شود</h2>
        {moves.length === 0 ? <p className="text-stone-500">مورد دیگری برای انتقال نیست.</p> :
          <ul className="list-disc pr-5">{moves.map((m: any) => <li key={m.label}>{faDigits(m.count)} {m.label}</li>)}</ul>}
        <p className="mt-2 text-xs text-stone-500">شماره‌ها، ایمیل‌ها، آدرس‌ها و گروه‌ها یکی می‌شوند (تکراری‌ها حذف می‌شوند). فیلدهای خالی رکورد اصلی از رکورد دوم پر می‌شوند. آدرس قدیمی رکورد دوم به رکورد اصلی هدایت می‌شود.</p>
      </Card>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      <div className="flex gap-2"><Button disabled={busy || loser.system} onClick={confirmMerge}>ادغام</Button><Button variant="ghost" onClick={() => router.back()}>انصراف</Button></div>
    </div>
  );
}

export default function Page() {
  return <Suspense><Merge /></Suspense>;
}
