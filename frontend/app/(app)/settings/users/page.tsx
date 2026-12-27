"use client";
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, KeyRound, Mail, Phone, RotateCcw, Search, Trash2, UserCheck, UserPlus, UserX, Users } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Badge, Button, Empty, Input, Label, ListSkeleton, Modal, Select, cn } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { SegTabs } from "@/components/ui/seg-tabs";
import { DeactivateWizard, DeleteUsers } from "@/components/users/shared";
import { OwnerChip, Photo } from "@/components/users/parts";

export default function UsersPage() {
  const qc = useQueryClient();
  const users = useQuery<any[]>({ queryKey: ["users"], queryFn: () => api("/users") });
  const roles = useQuery<any[]>({ queryKey: ["roles"], queryFn: () => api("/roles") });
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const [invite, setInvite] = useState(false);
  const [deact, setDeact] = useState<any>(null);
  const [pwUser, setPwUser] = useState<any>(null);
  const [tab, setTab] = useState("all");
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [removing, setRemoving] = useState<any[] | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["users"] });

  const all = users.data ?? [];
  const owner = all.find((u) => u.role.key === "owner");
  const everyone = all.filter((u) => u.id !== owner?.id);
  const staff = everyone.filter((u) => !u.deleted_at);
  const gone = everyone.filter((u) => u.deleted_at);
  const active = staff.filter((u) => u.is_active).length;
  const canManage = !!me.data?.permissions?.includes("users.manage");
  const mine = !!owner && owner.id === me.data?.id;
  const assignable = (roles.data ?? []).filter((r) => r.key !== "owner");
  const needle = q.trim().toLowerCase();
  const deletedTab = tab === "deleted" && gone.length > 0;
  const shown = (deletedTab ? gone : staff).filter((u) => (deletedTab || tab === "all" || (tab === "active") === u.is_active)
    && (!needle || `${u.full_name} ${u.email} ${u.mobile ?? ""}`.toLowerCase().includes(needle)));

  return (
    <div className="space-y-4">
      <PageHeader title="کاربران" description="همکاران، نقش هر کدام و دسترسی ورودشان"
        actions={canManage ? <Button onClick={() => setInvite(true)}><UserPlus size={16} aria-hidden />دعوت کاربر</Button> : undefined} />

      {owner && (
        <section className="flex flex-col items-center gap-4 text-center sm:flex-row sm:flex-wrap sm:gap-5 sm:text-start rounded-xl bg-rail p-5 text-rail-fg shadow-md md:p-6">
          <Photo user={owner} size={84} editable={mine} onDone={refresh} className="bg-card ring-4 ring-accent" />
          <div className="min-w-0 space-y-2 sm:flex-1">
            {mine ? <Link href={`/settings/users/${owner.id}`} className="block text-2xl font-extrabold hover:underline">{owner.full_name}</Link>
              : <h2 className="text-2xl font-extrabold">{owner.full_name}</h2>}
            <div className="flex flex-wrap items-center justify-center gap-3 text-sm sm:justify-start"><OwnerChip />
              {mine && <><span dir="ltr" className="opacity-80">{owner.email}</span><span className="opacity-70">آخرین ورود: {owner.last_login_at ? ago(owner.last_login_at) : "هرگز"}</span></>}</div>
          </div>
          {mine && <button type="button" onClick={() => setPwUser(owner)} className="inline-flex min-h-10 items-center gap-2 rounded-md bg-rail-on px-4 text-sm font-bold transition hover:bg-rail-hover"><KeyRound size={16} aria-hidden />تعیین رمز</button>}
        </section>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <SegTabs value={tab} onChange={setTab} items={[
          { key: "all", label: `همه (${faDigits(staff.length)})`, icon: Users },
          { key: "active", label: `فعال (${faDigits(active)})`, icon: UserCheck },
          { key: "inactive", label: `غیرفعال (${faDigits(staff.length - active)})`, icon: UserX },
          ...(gone.length ? [{ key: "deleted", label: `حذف‌شده (${faDigits(gone.length)})`, icon: Trash2 }] : [])]} />
        <div className="relative min-w-56 flex-1">
          <Search size={16} aria-hidden className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-hint" />
          <Input aria-label="جستجوی کاربر" placeholder="جستجوی نام، ایمیل یا موبایل" style={{ paddingInlineStart: "2.5rem" }} value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
      </div>

      {canManage && tab === "inactive" && shown.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-card p-3">
          <p className="flex-1 text-sm text-hint">{picked.length ? `${faDigits(picked.length)} کاربر انتخاب شده` : "همکارانی را که از شرکت رفته‌اند انتخاب کنید."}</p>
          <Button variant="ghost" onClick={() => setPicked(picked.length === shown.length ? [] : shown.map((u) => u.id))}>{picked.length === shown.length ? "برداشتن انتخاب‌ها" : "انتخاب همه"}</Button>
          <Button variant="danger" disabled={!picked.length} onClick={() => setRemoving(staff.filter((u) => picked.includes(u.id) && !u.is_active))}><Trash2 size={15} aria-hidden />حذف انتخاب‌شده‌ها</Button>
        </div>
      )}

      {users.isLoading ? <ListSkeleton rows={6} /> : shown.length === 0 ? <Empty title="کاربری پیدا نشد" /> :
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((u) => (
            <article key={u.id} className="flex flex-col rounded-xl border border-line bg-card shadow-sm transition hover:shadow-md">
              <div className="flex items-start gap-3 p-4">
                <Photo user={u} size={56} editable={canManage && !u.deleted_at} onDone={refresh} />
                <div className="min-w-0 flex-1">
                  <h3 className="truncate font-extrabold"><Link href={`/settings/users/${u.id}`} className="hover:text-brand">{u.full_name}</Link></h3>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5">
                    <Badge tone={u.is_active ? "success" : "neutral"} dot>{u.deleted_at ? "حذف‌شده" : u.is_active ? "فعال" : "غیرفعال"}</Badge>
                    {u.code != null && <span className="text-xs text-hint">کد {faDigits(u.code)}</span>}
                  </div>
                </div>
                {canManage && tab === "inactive" && <input type="checkbox" className="h-5 w-5 shrink-0 cursor-pointer accent-[var(--brand)]" aria-label={`انتخاب ${u.full_name}`}
                  checked={picked.includes(u.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, u.id] : picked.filter((x) => x !== u.id))} />}
              </div>
              <dl className="flex-1 space-y-1.5 px-4 pb-3 text-xs text-hint">
                <div className="flex items-center gap-2"><Mail size={14} aria-label="ایمیل" className="shrink-0" /><dd dir="ltr" className="truncate">{u.email}</dd></div>
                {u.mobile && <div className="flex items-center gap-2"><Phone size={14} aria-label="موبایل" className="shrink-0" /><dd dir="ltr">{faDigits(u.mobile)}</dd></div>}
                <div className="flex items-center gap-2"><Clock size={14} aria-hidden className="shrink-0" /><dd>آخرین ورود: {u.last_login_at ? ago(u.last_login_at) : "هرگز"}</dd></div>
                {u.avatar && canManage && !u.deleted_at && <button type="button" className="text-danger hover:underline" onClick={async () => { await api(`/users/${u.id}/avatar`, { method: "DELETE" }); refresh(); }}>حذف عکس</button>}
              </dl>
              {canManage && u.deleted_at ? (
                <div className="border-t border-line p-3">
                  <Button variant="secondary" className="w-full" onClick={async () => {
                    try { await api(`/users/${u.id}/restore`, { method: "POST" }); } catch (er) { alert(er instanceof ApiError ? er.message : "خطا"); }
                    refresh();
                  }}><RotateCcw size={15} aria-hidden />بازگرداندن</Button>
                </div>
              ) : canManage ? (
                <div className="space-y-2 border-t border-line p-3">
                  <Select aria-label={`نقش ${u.full_name}`} className="w-full" value={u.role.id} onChange={async (e) => {
                    try { await api(`/users/${u.id}`, { method: "PATCH", json: { role_id: e.target.value } }); }
                    catch (er) { alert(er instanceof ApiError ? er.message : "خطا"); }
                    refresh();
                  }}>
                    {(assignable.length ? assignable : [u.role]).map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </Select>
                  <div className="flex gap-2">
                    <Button variant="ghost" className="flex-1" onClick={() => setPwUser(u)}>تعیین رمز</Button>
                    {u.is_active ? <Button variant="ghost" className={cn("flex-1", "text-danger")} onClick={() => setDeact(u)}>غیرفعال کردن</Button>
                      : <Button variant="secondary" className="flex-1" onClick={async () => { await api(`/users/${u.id}/activate`, { method: "POST" }); refresh(); }}>فعال کردن</Button>}
                  </div>
                  {!u.is_active && <Button variant="ghost" className="w-full text-danger" onClick={() => setRemoving([u])}><Trash2 size={15} aria-hidden />حذف کاربر</Button>}
                </div>
              ) : <div className="border-t border-line p-3"><Badge tone="brand">{u.role.name}</Badge></div>}
            </article>
          ))}
        </div>}

      <InviteModal open={invite} onClose={() => setInvite(false)} roles={assignable} onDone={refresh} />
      {pwUser && <PasswordModal user={pwUser} onClose={() => setPwUser(null)} />}
      {removing && <DeleteUsers list={removing} users={all} onClose={() => setRemoving(null)} onDone={() => { setPicked([]); refresh(); }} />}
      {deact && <DeactivateWizard user={deact} users={all} onClose={() => setDeact(null)} onDone={refresh} />}
    </div>
  );
}

function InviteModal({ open, onClose, roles, onDone }: any) {
  const [f, setF] = useState({ full_name: "", email: "", mobile: "", password: "", role_id: "" });
  const [err, setErr] = useState("");
  async function save() {
    try {
      await api("/users", { method: "POST", json: { ...f, role_id: f.role_id || roles.find((r: any) => r.key === "user")?.id } });
      onDone(); onClose();
    } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  return (
    <Modal open={open} onClose={onClose} title="دعوت کاربر جدید">
      <div className="space-y-3">
        {[["full_name", "نام و نام خانوادگی"], ["email", "ایمیل"], ["mobile", "موبایل"], ["password", "رمز عبور اولیه (حداقل ۸ حرف)"]].map(([k, l]) => (
          <div key={k}><Label>{l}</Label><Input dir={k === "full_name" ? "rtl" : "ltr"} type={k === "password" ? "password" : "text"}
            value={(f as any)[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>
        ))}
        <div><Label>نقش</Label>
          <Select value={f.role_id} onChange={(e) => setF({ ...f, role_id: e.target.value })}>
            <option value="">کاربر</option>{roles.map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </Select></div>
        {err && <p className="text-sm text-danger">{err}</p>}
        <div className="flex gap-2"><Button onClick={save}>ذخیره</Button><Button variant="ghost" onClick={onClose}>انصراف</Button></div>
      </div>
    </Modal>
  );
}

function PasswordModal({ user, onClose }: any) {
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState("");
  const [done, setDone] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    try { await api(`/users/${user.id}/password`, { method: "POST", json: { password } }); setDone(true); setMsg("رمز ذخیره شد"); }
    catch (er) { setMsg(er instanceof ApiError ? er.message : "خطا"); }
  }
  return (
    <Modal open onClose={onClose} title={`تعیین رمز برای ${user.full_name}`}>
      <form className="space-y-3 text-sm" onSubmit={save}>
        <p className="ltr text-left text-hint">{user.email}</p>
        <div><Label>رمز جدید (حداقل ۸ حرف)</Label><Input dir="ltr" type="text" autoComplete="off" minLength={8} required value={password} onChange={(e) => { setPassword(e.target.value); setDone(false); setMsg(""); }} /></div>
        {msg && <p className={done ? "text-success" : "text-danger"}>{msg}</p>}
        <div className="flex gap-2"><Button type="submit">ذخیره</Button><Button type="button" variant="ghost" onClick={onClose}>بستن</Button></div>
      </form>
    </Modal>
  );
}
