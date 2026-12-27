"use client";
// One staff member: photo, contact details, role (what they may do), visibility group (what they see), password.
import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Check, Clock, ShieldCheck, X } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { ago } from "@/lib/jalali";
import { Badge, Button, Card, cn, Input, Label, ListSkeleton, Select } from "@/components/ui";
import { DeactivateWizard, DeleteUsers } from "@/components/users/shared";
import { OwnerChip, Photo } from "@/components/users/parts";

const ENT: Record<string, string> = { deal: "معاملات", case: "کارت‌ها", person: "اشخاص", company: "شرکت‌ها" };

export default function UserProfilePage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const users = useQuery<any[]>({ queryKey: ["users"], queryFn: () => api("/users") });
  const roles = useQuery<any[]>({ queryKey: ["roles"], queryFn: () => api("/roles") });
  const perms = useQuery<any[]>({ queryKey: ["permissions"], queryFn: () => api("/permissions") });
  const groups = useQuery<any>({ queryKey: ["vgroups"], queryFn: () => api("/visibility-groups") });
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const [removing, setRemoving] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const [password, setPassword] = useState("");
  const [deact, setDeact] = useState(false);
  const u = users.data?.find((x) => x.id === id);
  const refresh = () => qc.invalidateQueries({ queryKey: ["users"] });

  async function run(job: () => Promise<unknown>, done: string) {
    try { await job(); setMsg({ text: done, ok: true }); }
    catch (e) { setMsg({ text: e instanceof ApiError ? e.message : "انجام نشد", ok: false }); }
    refresh();
  }
  const patch = (json: any) => run(() => api(`/users/${id}`, { method: "PATCH", json }), "ذخیره شد");

  if (!u || !me.data) return users.isLoading || me.isLoading ? <ListSkeleton rows={5} /> : <p className="text-sm text-hint">کاربر پیدا نشد</p>;
  const role = roles.data?.find((r) => r.id === u.role.id);
  const isOwner = u.role.key === "owner" || role?.key === "owner";
  const canManage = !!me.data.permissions?.includes("users.manage");
  const group = groups.data?.groups.find((g: any) => g.id === u.visibility_group_id);

  const back = <Link href="/settings/users" className="inline-flex items-center gap-1.5 text-sm text-brand hover:underline"><ArrowRight size={15} aria-hidden />همه‌ی کاربران</Link>;

  // the owner, seen by someone else: photo, name and that they are the owner; nothing more
  if (isOwner && me.data.id !== u.id) return (
    <div className="space-y-4">
      {back}
      <section className="mx-auto flex max-w-md flex-col items-center gap-4 rounded-xl bg-rail p-8 text-center text-rail-fg shadow-md">
        <Photo user={u} size={128} editable={false} onDone={refresh} className="bg-card ring-4 ring-accent" />
        <h1 className="text-2xl font-extrabold">{u.full_name}</h1>
        <OwnerChip />
      </section>
    </div>
  );

  if (u.deleted_at) return (
    <div className="space-y-4">
      {back}
      {msg && <p role="status" className={cn("rounded-lg p-3 text-sm", msg.ok ? "bg-success-soft text-success" : "bg-danger-soft text-danger")}>{msg.text}</p>}
      <Card><div className="flex flex-col items-center gap-3 py-4 text-center">
        <Photo user={u} size={96} editable={false} onDone={refresh} />
        <h1 className="text-xl font-extrabold">{u.full_name}</h1>
        <p className="max-w-[50ch] text-sm text-hint">این کاربر حذف شده است. نامش روی کارها و سوابق قدیمی باقی مانده است.</p>
        {me.data.permissions?.includes("users.manage") && <Button onClick={() => run(() => api(`/users/${id}/restore`, { method: "POST" }), "کاربر بازگردانده شد")}>بازگرداندن</Button>}
      </div></Card>
    </div>
  );

  return (
    <div className="space-y-4">
      {back}
      {msg && <p role="status" className={cn("rounded-lg p-3 text-sm", msg.ok ? "bg-success-soft text-success" : "bg-danger-soft text-danger")}>{msg.text}</p>}

      <header className="flex flex-wrap items-center gap-5 rounded-xl bg-rail p-5 text-rail-fg shadow-md md:p-6">
        <Photo user={u} size={104} editable={canManage || me.data.id === u.id} onDone={refresh} className="bg-card ring-4 ring-accent" />
        <div className="min-w-0 flex-1 space-y-2">
          <h1 className="text-2xl font-extrabold">{u.full_name}</h1>
          <div className="flex flex-wrap items-center gap-2">
            {isOwner ? <OwnerChip /> : <span className="flex flex-wrap gap-2 rounded-full bg-card p-1"><Badge tone="brand">{u.role.name}</Badge><Badge tone={u.is_active ? "success" : "neutral"} dot>{u.is_active ? "فعال" : "غیرفعال"}</Badge></span>}
          </div>
          <p className="text-sm opacity-80"><bdi dir="ltr">{u.email}</bdi></p>
          <p className="flex items-center gap-1.5 text-xs opacity-70"><Clock size={13} aria-hidden />آخرین ورود: {u.last_login_at ? ago(u.last_login_at) : "هرگز"}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {!isOwner && canManage && !u.is_active && me.data.id !== u.id && <Button variant="danger" onClick={() => setRemoving(true)}>حذف کاربر</Button>}
          {u.avatar && <Button variant="secondary" onClick={() => run(() => api(`/users/${id}/avatar`, { method: "DELETE" }), "عکس حذف شد")}>حذف عکس</Button>}
          {!isOwner && canManage && (u.is_active ? <Button variant="danger" onClick={() => setDeact(true)}>غیرفعال کردن</Button>
            : <Button onClick={() => run(() => api(`/users/${id}/activate`, { method: "POST" }), "کاربر فعال شد")}>فعال کردن</Button>)}
        </div>
      </header>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="مشخصات">
          <form key={u.full_name + u.mobile} className="space-y-3" onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            patch({ full_name: f.get("full_name"), mobile: f.get("mobile") || null });
          }}>
            <div><Label>نام و نام خانوادگی</Label><Input name="full_name" defaultValue={u.full_name} required minLength={2} /></div>
            <div><Label>موبایل</Label><Input name="mobile" defaultValue={u.mobile ?? ""} dir="ltr" /></div>
            <Button type="submit">ذخیره</Button>
          </form>
        </Card>

        <Card title="رمز ورود">
          <form className="space-y-3" onSubmit={async (e) => {
            e.preventDefault();
            await run(() => api(`/users/${id}/password`, { method: "POST", json: { password } }), "رمز ذخیره شد");
          }}>
            <div><Label>رمز جدید (حداقل ۸ حرف)</Label><Input dir="ltr" autoComplete="off" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} /></div>
            <Button type="submit">تعیین رمز</Button>
          </form>
        </Card>
      </div>

      {isOwner ? (
        <Card><div className="flex items-center gap-4">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-success-soft text-success"><ShieldCheck size={24} aria-hidden /></span>
          <div><h2 className="font-extrabold">همه‌ی تنظیمات و دسترسی‌ها برای شما باز است</h2>
            <p className="text-sm text-hint">این اکانت را فقط خودتان تغییر می‌دهید. دیگران تنها عکس، نام و مالک بودن شما را می‌بینند.</p></div>
        </div></Card>
      ) : (<>
      <Card title="نقش و دسترسی عملیاتی">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <Select aria-label="نقش" value={u.role.id} onChange={(e) => patch({ role_id: e.target.value })}>
            {(roles.data?.filter((r: any) => r.key !== "owner") ?? [u.role]).map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </Select>
          <Link href="/settings/roles" className="text-sm text-brand hover:underline">ساخت نقش جدید یا تغییر دسترسی‌ها</Link>
        </div>
        <ul className="grid gap-1.5 text-sm sm:grid-cols-2">
          {(perms.data ?? []).map((p) => {
            const on = isOwner || !!role?.permissions?.includes(p.key);
            return <li key={p.key} className={cn("flex items-center gap-2 rounded-lg border border-ov12 px-2.5 py-1.5", on ? "bg-success-soft" : "text-hint")}>
              {on ? <Check size={14} className="text-success" aria-label="دارد" /> : <X size={14} aria-label="ندارد" />}{p.label}</li>;
          })}
        </ul>
      </Card>

      <Card title="مجوز مشاهده">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <Select aria-label="گروه مشاهده" value={u.visibility_group_id ?? ""} onChange={(e) => patch({ visibility_group_id: e.target.value || null })}>
            <option value="">بدون گروه (فقط موارد خودش)</option>
            {(groups.data?.groups ?? []).map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}
          </Select>
          <Link href="/settings/visibility" className="text-sm text-brand hover:underline">ساخت گروه یا تغییر قواعد</Link>
        </div>
        {isOwner ? <p className="text-sm text-hint">مالک همه چیز را می‌بیند.</p> : (
          <ul className="grid gap-1.5 text-sm sm:grid-cols-2">
            {Object.entries(ENT).map(([k, l]) => <li key={k} className="rounded-lg border border-ov12 px-2.5 py-1.5"><b>{l}:</b> {group ? groups.data.levels[group.rules[k]] : "فقط مسئول"}</li>)}
          </ul>
        )}
      </Card>

      </>)}

      {removing && <DeleteUsers list={[u]} users={users.data ?? []} onClose={() => setRemoving(false)} onDone={refresh} />}
      {deact && <DeactivateWizard user={u} users={users.data ?? []} onClose={() => setDeact(false)} onDone={refresh} />}
    </div>
  );
}
