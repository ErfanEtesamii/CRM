"use client";
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Button, Card, Info, Input } from "@/components/ui";

export default function SecurityPage() {
  const qc = useQueryClient();
  const sec = useQuery({ queryKey: ["security"], queryFn: () => api("/security") });
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => api("/sessions") });
  const [ips, setIps] = useState("");
  const [notify, setNotify] = useState<string[]>([]);
  const [maxFail, setMaxFail] = useState(3);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    if (sec.data) { setIps(sec.data.ip_allowlist.join("\n")); setNotify(sec.data.notify_on); setMaxFail(sec.data.max_failed_logins); }
  }, [sec.data]);
  const body = () => ({ ip_allowlist: ips.split(/\s+/).filter(Boolean), notify_on: notify, max_failed_logins: maxFail });
  async function save() {
    try { await api("/security", { method: "PUT", json: body() }); setMsg("ذخیره شد"); qc.invalidateQueries({ queryKey: ["security"] }); }
    catch (e) { setMsg(e instanceof ApiError ? e.message : "خطا"); }
  }
  async function test() {
    const r = await api("/security/test-ip", { method: "POST", json: body() });
    setMsg(`آی‌پی فعلی شما ${r.ip} است و ${r.allowed ? "مجاز است" : "در این فهرست مجاز نیست"}.`);
  }
  if (!sec.data) return null;
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">امنیت</h1>
      <Card className="space-y-3">
        <h2 className="font-bold">آی‌پی‌های مجاز <Info text="اگر فهرست خالی باشد ورود از همه‌جا مجاز است. هر خط یک آی‌پی یا بازه مثل 192.168.1.0/24" /></h2>
        <textarea dir="ltr" rows={4} className="w-full rounded-lg border p-2 font-mono text-sm" value={ips} onChange={(e) => setIps(e.target.value)} />
        <div className="flex gap-2"><Button variant="outline" onClick={test}>آزمایش آی‌پی فعلی من</Button></div>
        <h2 className="pt-2 font-bold">اعلان‌های امنیتی</h2>
        {Object.entries(sec.data.events).map(([k, l]) => (
          <label key={k} className="flex gap-2 text-sm">
            <input type="checkbox" checked={notify.includes(k)} onChange={(e) => setNotify(e.target.checked ? [...notify, k] : notify.filter((x) => x !== k))} />{l as string}
          </label>
        ))}
        <label className="block text-sm">حداکثر ورود ناموفق پیش از قفل شدن
          <Input className="mt-1 w-24" value={faDigits(maxFail)} onChange={(e) => setMaxFail(Number(toAsciiDigits(e.target.value)) || 3)} /></label>
        {msg && <p className="text-sm text-brand">{msg}</p>}
        <Button onClick={save}>ذخیره</Button>
      </Card>
      <Card>
        <h2 className="mb-2 font-bold">نشست‌های فعال</h2>
        {(sessions.data ?? []).map((s: any) => (
          <div key={s.id} className="flex items-center justify-between border-t py-2 text-sm">
            <span>{s.user} — <span className="ltr">{s.ip}</span> — {ago(s.last_seen_at)}</span>
            <Button variant="ghost" onClick={async () => { await api(`/sessions/${s.family_id}/revoke`, { method: "POST" }); qc.invalidateQueries({ queryKey: ["sessions"] }); }}>بستن نشست</Button>
          </div>
        ))}
      </Card>
    </div>
  );
}
