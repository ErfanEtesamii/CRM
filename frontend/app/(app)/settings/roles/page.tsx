"use client";
// «دسترسی عملیاتی»: roles list | users in role | permission checklist with descriptions.
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Button, Card, Input, cn } from "@/components/ui";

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
  useEffect(() => { if (sel) { setChecked(sel.permissions); setName(sel.name); } }, [sel]);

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
  return (
    <div className="grid gap-4 lg:grid-cols-[220px_220px_1fr]">
      <Card className="p-2">
        <h2 className="p-2 font-bold">نقش‌ها</h2>
        {(roles.data ?? []).map((r: any) => (
          <button key={r.id} onClick={() => { setSel(r); setMsg(""); }} className={cn("block w-full rounded px-3 py-2 text-right text-sm", sel?.id === r.id && "bg-brand-soft text-brand")}>{r.name}</button>
        ))}
        <button className="mt-2 w-full rounded px-3 py-2 text-right text-sm text-brand" onClick={() => setSel({ id: "new", name: "", permissions: [] })}>+ نقش جدید</button>
      </Card>
      <Card className="p-2">
        <h2 className="p-2 font-bold">کاربران این نقش</h2>
        {(users.data ?? []).filter((u: any) => u.role.id === sel?.id).map((u: any) => <p key={u.id} className="px-3 py-1 text-sm">{u.full_name}</p>)}
      </Card>
      <Card>
        <div className="mb-3 flex gap-2"><Input value={name} onChange={(e) => setName(e.target.value)} disabled={isOwner} aria-label="نام نقش" />
          <Button onClick={save} disabled={isOwner}>ذخیره</Button></div>
        {isOwner && <p className="mb-2 text-sm text-stone-500">مالک همیشه به همه بخش‌ها دسترسی دارد.</p>}
        {msg && <p className="mb-2 text-sm text-brand">{msg}</p>}
        <div className="grid gap-2 md:grid-cols-2">
          {(perms.data ?? []).map((p: any) => (
            <label key={p.key} className="flex gap-2 rounded-lg border p-2 text-sm">
              <input type="checkbox" disabled={isOwner} checked={isOwner || checked.includes(p.key)}
                onChange={(e) => setChecked(e.target.checked ? [...checked, p.key] : checked.filter((k) => k !== p.key))} />
              <span><span className="font-medium">{p.label}</span><br /><span className="text-xs text-stone-500">{p.description}</span></span>
            </label>
          ))}
        </div>
      </Card>
    </div>
  );
}
