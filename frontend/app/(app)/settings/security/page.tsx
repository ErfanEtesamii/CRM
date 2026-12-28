"use client";
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Globe2, Laptop, Lock, LogOut, ShieldCheck } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Button, Card, Empty, Info, Input, Switch } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const Ico = ({ icon: I, tone }: { icon: any; tone: string }) => <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-on-accent" style={{ background: tone }}><I size={16} aria-hidden /></span>;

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
  const list: any[] = sessions.data ?? [];
  return (
    <div className="max-w-4xl space-y-3 pb-24">
      <PageHeader title="امنیت" description="محدودکردن ورود به آی‌پی‌های مشخص، اعلان رویدادهای امنیتی، قفل حساب و مدیریت نشست‌های فعال." />

      <Card title={<><Ico icon={Globe2} tone="var(--accent-2)" />آی‌پی‌های مجاز <Info text="اگر فهرست خالی باشد ورود از همه‌جا مجاز است. هر خط یک آی‌پی یا بازه مثل 192.168.1.0/24" /></>}
        summary={sec.data.ip_allowlist.length ? `${faDigits(sec.data.ip_allowlist.length)} نشانی مجاز` : "بدون محدودیت"}>
        <textarea dir="ltr" rows={4} aria-label="آی‌پی‌های مجاز" placeholder="192.168.1.0/24" className="w-full rounded-xl border border-line bg-field p-3 font-mono text-sm" value={ips} onChange={(e) => setIps(e.target.value)} />
        <div className="mt-3"><Button variant="outline" onClick={test}>آزمایش آی‌پی فعلی من</Button></div>
      </Card>

      <div className="grid items-start gap-3 md:grid-cols-2">
        <Card title={<><Ico icon={Bell} tone="var(--accent)" />اعلان‌های امنیتی</>} summary={`${faDigits(sec.data.notify_on.length)} رویداد به مدیر خبر داده می‌شود`}>
          <div className="space-y-2">
            {Object.entries(sec.data.events).map(([k, l]) => (
              <div key={k} className="flex items-center gap-3 rounded-xl bg-ov px-3 py-2.5 text-sm">
                <Switch label={l as string} checked={notify.includes(k)} onChange={(v) => setNotify(v ? [...notify, k] : notify.filter((x) => x !== k))} /><span>{l as string}</span>
              </div>
            ))}
          </div>
        </Card>
        <Card title={<><Ico icon={Lock} tone="var(--purple)" />قفل حساب</>} summary={`پس از ${faDigits(sec.data.max_failed_logins)} ورود ناموفق`}>
          <label className="block text-sm">حداکثر ورود ناموفق پیش از قفل شدن
            <Input className="mt-2 w-28 text-center text-lg font-extrabold" value={faDigits(maxFail)} onChange={(e) => setMaxFail(Number(toAsciiDigits(e.target.value)) || 3)} /></label>
        </Card>
      </div>

      <div className="fixed inset-x-0 bottom-0 z-20 flex items-center gap-3 border-t border-line bg-card p-3 shadow-pop lg:start-[264px]">
        <Button size="lg" onClick={save}><ShieldCheck size={17} aria-hidden /> ذخیره تنظیمات امنیتی</Button>
        {msg && <p role="status" className="rounded-lg bg-brand-soft px-3 py-1.5 text-sm text-brand">{msg}</p>}
      </div>

      <Card title={<><Ico icon={Laptop} tone="var(--green-deco)" />نشست‌های فعال</>}>
        {list.length === 0 ? <Empty title="نشست فعالی نیست" /> : (
          <ul className="space-y-2">
            {list.map((s: any) => (
              <li key={s.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-card p-3 text-sm transition hover:shadow-sm">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-brand-soft font-black text-brand">{String(s.user ?? "?").trim().charAt(0)}</span>
                <div className="min-w-0 flex-1"><b className="block truncate">{s.user}</b><span className="text-xs text-hint"><span dir="ltr" className="font-mono">{s.ip}</span><span className="mx-2">|</span>{ago(s.last_seen_at)}</span></div>
                <Button variant="outline" size="sm" onClick={async () => { await api(`/sessions/${s.family_id}/revoke`, { method: "POST" }); qc.invalidateQueries({ queryKey: ["sessions"] }); }}><LogOut size={14} aria-hidden /> بستن نشست</Button>
              </li>
            ))}
          </ul>)}
      </Card>
    </div>
  );
}
