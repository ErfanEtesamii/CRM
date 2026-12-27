"use client";
// «دسترسی عملیاتی»: roles list | users in role | permission checklist with descriptions.
import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Lock, Plus, ShieldCheck, Users as UsersIcon } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { Avatar, Badge, Button, Card, Input, cn } from "@/components/ui";

export default function RolesPage() {
  const qc = useQueryClient();
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api("/roles") });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const perms = useQuery({ queryKey: ["permissions"], queryFn: () => api("/permissions") });
  const [sel, setSel] = useState<any>(null);
  const [checked, setChecked] = useState<string[]>([]);
  const [name, setName] = useState("");
  const [msg, setMsg] = useState("");
  useEffect(() => { if (!sel && roles.data?.length) setSel(roles.data[0]); }, [roles.data, sel]);
  useEffect(() => { if (sel) { setChecked(sel.permissions); setName(sel.name); setMsg(""); } }, [sel]);

  async function save() {
    try {
      const r = sel.id === "new"
        ? await api("/roles", { method: "POST", json: { name, permissions: checked } })
        : await api(`/roles/${sel.id}`, { method: "PUT", json: { name, permissions: checked } });
      await qc.invalidateQueries({ queryKey: ["roles"] });
      setSel(r); setMsg("ذخیره شد");
    } catch (e) { setMsg(e instanceof ApiError ? e.message : "خطا"); }
  }
  const isOwner = sel?.key === "owner";
  const roleUsers = useMemo(() => (users.data ?? []).filter((u: any) => u.role.id === sel?.id && !u.deleted_at), [users.data, sel]);
  const permCount = (roleId: string) => roleId === sel?.id ? checked.length : (roles.data ?? []).find((r: any) => r.id === roleId)?.permissions?.length ?? 0;

  return (
    <div className="space-y-4">
      <header className="relative overflow-hidden rounded-2xl border border-line bg-gradient-to-bl from-brand-soft via-card to-card p-4 shadow-sm">
        <span aria-hidden className="absolute inset-x-0 top-0 h-1.5 bg-gradient-to-l from-accent via-brand to-teal" />
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-brand text-brand-on shadow-lift" aria-hidden><ShieldCheck size={20} /></span>
          <div className="min-w-0">
            <h1 className="text-lg font-bold leading-tight sm:text-xl">دسترسی عملیاتی و نقش‌ها</h1>
            <p className="mt-0.5 text-xs text-hint sm:text-sm">هر نقش را به کاربران بسپارید و دقیقاً مشخص کنید هرکدام به چه بخش‌هایی دسترسی دارند.</p>
          </div>
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-[17rem_1fr]">
        <div className="space-y-4">
          <Card className="p-2.5" title="نقش‌ها">
            <div className="space-y-1">
              {(roles.data ?? []).map((r: any) => (
                <button key={r.id} onClick={() => setSel(r)}
                  className={cn("flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-right text-sm transition",
                    sel?.id === r.id ? "bg-brand text-brand-on shadow-sm" : "hover:bg-ov")}>
                  <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg", sel?.id === r.id ? "bg-brand-on/20" : "bg-ov text-hint")} aria-hidden>
                    {r.key === "owner" ? <Lock size={14} /> : <ShieldCheck size={14} />}
                  </span>
                  <span className="min-w-0 flex-1 truncate font-bold">{r.name}</span>
                  <span className={cn("rounded-full px-1.5 py-0.5 text-[10px] font-bold", sel?.id === r.id ? "bg-brand-on/20" : "bg-ov text-hint")}>{permCount(r.id)}</span>
                </button>
              ))}
              <button className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-sm font-bold text-brand transition hover:bg-brand-soft" onClick={() => setSel({ id: "new", name: "", permissions: [] })}>
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-soft" aria-hidden><Plus size={14} /></span>نقش جدید
              </button>
            </div>
          </Card>
          <Card className="p-2.5" title={<span className="flex items-center gap-1.5"><UsersIcon size={14} aria-hidden /> کاربران این نقش <Badge>{roleUsers.length}</Badge></span>}>
            {roleUsers.length ? (
              <ul className="space-y-1">
                {roleUsers.map((u: any) => (
                  <li key={u.id} className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm transition hover:bg-ov">
                    <Avatar name={u.full_name} id={u.id} size={26} /><span className="truncate">{u.full_name}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="px-2 py-3 text-center text-xs text-hint">کسی این نقش را ندارد.</p>}
          </Card>
        </div>

        <Card>
          <div className="mb-4 flex flex-wrap items-center gap-2 border-b border-line pb-4">
            <Input className="max-w-xs" value={name} onChange={(e) => setName(e.target.value)} disabled={isOwner} aria-label="نام نقش" placeholder="نام نقش" />
            <Button onClick={save} disabled={isOwner}>ذخیره</Button>
            {isOwner && <Badge tone="info" dot>مالک همیشه به همه‌ی بخش‌ها دسترسی دارد</Badge>}
            {msg && <Badge tone="success" dot>{msg}</Badge>}
            <span className="ms-auto text-xs text-hint">{faCount(checked.length, isOwner ? (perms.data ?? []).length : undefined)} از {faCount((perms.data ?? []).length)} دسترسی فعال</span>
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {(perms.data ?? []).map((p: any) => {
              const on = isOwner || checked.includes(p.key);
              return (
                <label key={p.key} className={cn("group flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm transition",
                  isOwner && "cursor-not-allowed opacity-70",
                  on ? "border-brand/40 bg-brand-soft" : "border-line bg-card hover:border-accent/40 hover:bg-ov")}>
                  <span className={cn("mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition",
                    on ? "border-brand bg-brand text-brand-on" : "border-line bg-card2 text-transparent")} aria-hidden><Check size={13} /></span>
                  <input type="checkbox" className="sr-only" disabled={isOwner} checked={on}
                    onChange={(e) => setChecked(e.target.checked ? [...checked, p.key] : checked.filter((k) => k !== p.key))} />
                  <span className="min-w-0">
                    <span className="block font-bold">{p.label}</span>
                    <span className="mt-0.5 block text-xs text-hint">{p.description}</span>
                  </span>
                </label>
              );
            })}
          </div>
        </Card>
      </div>
    </div>
  );
}
function faCount(n: number, total?: number) { const d = "۰۱۲۳۴۵۶۷۸۹"; const s = (v: number) => String(v).replace(/\d/g, (c) => d[Number(c)]); return total != null ? s(total) : s(n); }
