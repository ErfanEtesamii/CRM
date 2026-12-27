"use client";
// One staff member: photo, contact details, role (what they may do), visibility group (what they see), password.
import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, Check, X } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { ago } from "@/lib/jalali";
import { Avatar, Badge, Button, Card, cn, Input, Label, Select } from "@/components/ui";
import { DeactivateWizard, squarePhoto } from "@/components/users/shared";

const ENT: Record<string, string> = { deal: "معاملات", case: "کارت‌ها", person: "اشخاص", company: "شرکت‌ها" };

export default function UserProfilePage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const users = useQuery<any[]>({ queryKey: ["users"], queryFn: () => api("/users") });
  const roles = useQuery<any[]>({ queryKey: ["roles"], queryFn: () => api("/roles") });
  const perms = useQuery<any[]>({ queryKey: ["permissions"], queryFn: () => api("/permissions") });
  const groups = useQuery<any>({ queryKey: ["vgroups"], queryFn: () => api("/visibility-groups") });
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

  if (!u) return <p className="text-sm text-hint">{users.isLoading ? "در حال بارگذاری…" : "کاربر پیدا نشد"}</p>;
  const role = roles.data?.find((r) => r.id === u.role.id);
  const isOwner = u.role.key === "owner" || role?.key === "owner";
  const group = groups.data?.groups.find((g: any) => g.id === u.visibility_group_id);

  return (
    <div className="space-y-4">
      <Link href="/settings/users" className="text-sm text-brand hover:underline">→ همه‌ی کاربران</Link>
      {msg && <p role="status" className={cn("rounded-lg p-2 text-sm", msg.ok ? "bg-success-soft text-success" : "bg-danger-soft text-danger")}>{msg.text}</p>}

      <Card>
        <div className="flex flex-wrap items-center gap-4">
          <Avatar name={u.full_name} id={u.id} size={96} />
          <div className="min-w-0 flex-1 space-y-1">
            <h1 className="text-xl font-bold">{u.full_name}</h1>
            <p className="ltr text-right text-sm text-hint">{u.email}</p>
            <p className="text-xs text-hint">آخرین ورود: {u.last_login_at ? ago(u.last_login_at) : "هرگز"}</p>
            {u.is_active ? <Badge tone="green">فعال</Badge> : <Badge>غیرفعال</Badge>}
          </div>
          <div className="flex flex-wrap gap-2">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-sm font-bold text-on-accent">
              <Camera size={15} /> انتخاب عکس
              <input type="file" accept="image/*" className="sr-only" onChange={async (e) => {
                const file = e.target.files?.[0]; e.target.value = "";
                if (!file) return;
                await run(async () => {
                  const body = new FormData();
                  body.append("file", await squarePhoto(file), "avatar.jpg");
                  await api(`/users/${id}/avatar`, { method: "POST", body });
                }, "عکس ذخیره شد");
              }} />
            </label>
            {u.avatar && <Button variant="outline" onClick={() => run(() => api(`/users/${id}/avatar`, { method: "DELETE" }), "عکس حذف شد")}>حذف عکس</Button>}
            {u.is_active ? <Button variant="ghost" onClick={() => setDeact(true)}>غیرفعال کردن</Button>
              : <Button variant="outline" onClick={() => run(() => api(`/users/${id}/activate`, { method: "POST" }), "کاربر فعال شد")}>فعال کردن</Button>}
          </div>
        </div>
      </Card>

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

      <Card title="نقش و دسترسی عملیاتی">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <Select aria-label="نقش" value={u.role.id} onChange={(e) => patch({ role_id: e.target.value })}>
            {(roles.data ?? [u.role]).map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}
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

      {deact && <DeactivateWizard user={u} users={users.data ?? []} onClose={() => setDeact(false)} onDone={refresh} />}
    </div>
  );
}
