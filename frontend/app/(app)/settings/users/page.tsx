"use client";
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, ImageOff, KeyRound, RotateCcw, Search, Trash2, UserCheck, UserPlus, UserX, Users } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Badge, Button, Empty, Input, Label, ListSkeleton, Modal, Select, cn } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { SegTabs } from "@/components/ui/seg-tabs";
import { DeactivateWizard, DeleteUsers } from "@/components/users/shared";
import { OwnerChip, Photo } from "@/components/users/parts";

const iconButton = "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md transition hover:bg-ov";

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
        <section className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-gradient-to-l from-[var(--brand-soft)] to-[var(--card)] px-3 py-2.5">
          <Photo user={owner} size={40} editable={mine} onDone={refresh} className="ring-2 ring-[var(--card)]" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              {mine ? <Link href={`/settings/users/${owner.id}`} className="text-sm font-extrabold hover:text-brand">{owner.full_name}</Link>
                : <h2 className="text-sm font-extrabold">{owner.full_name}</h2>}
              <OwnerChip />
            </div>
            {mine && <p className="flex flex-wrap gap-x-3 text-xs text-hint"><span dir="ltr">{owner.email}</span><span>آخرین ورود: {owner.last_login_at ? ago(owner.last_login_at) : "هرگز"}</span></p>}
          </div>
          {mine && <Button variant="secondary" size="sm" onClick={() => setPwUser(owner)}><KeyRound size={14} aria-hidden />تعیین رمز</Button>}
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
        <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          {shown.map((u) => (
            <article key={u.id} className="group/card relative flex flex-col overflow-hidden rounded-xl border border-line bg-card transition duration-200 hover:-translate-y-0.5 hover:border-[var(--brand)] hover:shadow-md">
              <div aria-hidden className="absolute inset-x-0 top-0 h-11 bg-gradient-to-b from-[var(--brand-soft)] to-transparent" />
              {canManage && tab === "inactive" && <input type="checkbox" className="absolute start-2.5 top-2.5 z-10 cursor-pointer" aria-label={`انتخاب ${u.full_name}`}
                checked={picked.includes(u.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, u.id] : picked.filter((x) => x !== u.id))} />}
              {u.avatar && canManage && !u.deleted_at && <button type="button" aria-label={`حذف عکس ${u.full_name}`} title="حذف عکس"
                className={cn(iconButton, "absolute end-1.5 top-1.5 z-10 h-7 w-7 text-hint hover:text-danger [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:focus:opacity-100 [@media(hover:hover)]:group-hover/card:opacity-100")}
                onClick={async () => { await api(`/users/${u.id}/avatar`, { method: "DELETE" }); refresh(); }}><ImageOff size={13} aria-hidden /></button>}

              <div className="relative flex flex-1 flex-col items-center px-3 pb-2.5 pt-3 text-center">
                <Photo user={u} size={48} editable={canManage && !u.deleted_at} onDone={refresh} className="ring-2 ring-[var(--card)]" />
                <h3 className="mt-1.5 w-full truncate text-sm font-extrabold"><Link href={`/settings/users/${u.id}`} className="hover:text-brand">{u.full_name}</Link></h3>
                <p className="flex items-center gap-1.5 text-xs text-hint">
                  <span aria-hidden className={cn("h-1.5 w-1.5 rounded-full", u.is_active && !u.deleted_at ? "bg-success" : "bg-hint")} />
                  {u.deleted_at ? "حذف‌شده" : u.is_active ? "فعال" : "غیرفعال"}
                  {u.code != null && <span>، کد {faDigits(u.code)}</span>}
                </p>
                <p dir="ltr" title={u.email} className="mt-1 w-full truncate text-xs text-hint">{u.email}</p>
                {u.mobile && <p dir="ltr" className="text-xs text-hint">{faDigits(u.mobile)}</p>}
                <p className="mt-auto flex items-center gap-1 pt-1 text-[11px] text-hint"><Clock size={11} aria-hidden />آخرین ورود: {u.last_login_at ? ago(u.last_login_at) : "هرگز"}</p>
              </div>

              <div className="flex items-center gap-1 border-t border-line bg-ov4 p-1.5">
                {canManage && u.deleted_at ? (
                  <Button variant="ghost" size="sm" className="flex-1" onClick={async () => {
                    try { await api(`/users/${u.id}/restore`, { method: "POST" }); } catch (er) { alert(er instanceof ApiError ? er.message : "خطا"); }
                    refresh();
                  }}><RotateCcw size={14} aria-hidden />بازگرداندن</Button>
                ) : canManage ? (
                  <>
                    <Select aria-label={`نقش ${u.full_name}`} className="h-8 min-h-8 min-w-0 flex-1 px-2 !py-0 text-xs md:h-8 md:min-h-8" value={u.role.id} onChange={async (e) => {
                      try { await api(`/users/${u.id}`, { method: "PATCH", json: { role_id: e.target.value } }); }
                      catch (er) { alert(er instanceof ApiError ? er.message : "خطا"); }
                      refresh();
                    }}>
                      {(assignable.length ? assignable : [u.role]).map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}
                    </Select>
                    <button type="button" className={iconButton} aria-label={`تعیین رمز ${u.full_name}`} title="تعیین رمز" onClick={() => setPwUser(u)}><KeyRound size={15} aria-hidden /></button>
                    {u.is_active
                      ? <button type="button" className={cn(iconButton, "text-danger hover:bg-danger-soft")} aria-label={`غیرفعال کردن ${u.full_name}`} title="غیرفعال کردن" onClick={() => setDeact(u)}><UserX size={15} aria-hidden /></button>
                      : <>
                          <button type="button" className={cn(iconButton, "text-success hover:bg-success-soft")} aria-label={`فعال کردن ${u.full_name}`} title="فعال کردن" onClick={async () => { await api(`/users/${u.id}/activate`, { method: "POST" }); refresh(); }}><UserCheck size={15} aria-hidden /></button>
                          <button type="button" className={cn(iconButton, "text-danger hover:bg-danger-soft")} aria-label={`حذف ${u.full_name}`} title="حذف کاربر" onClick={() => setRemoving([u])}><Trash2 size={15} aria-hidden /></button>
                        </>}
                  </>
                ) : <span className="mx-auto"><Badge tone="brand">{u.role.name}</Badge></span>}
              </div>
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
