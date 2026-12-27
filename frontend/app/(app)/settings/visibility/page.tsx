"use client";
// «مجوز مشاهده»: groups, members, per-entity visibility level.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Button, Card, Info, Input, Select } from "@/components/ui";

const ENT: Record<string, string> = { deal: "معاملات", case: "کارت‌ها", person: "اشخاص", company: "شرکت‌ها" };

export default function VisibilityPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["vgroups"], queryFn: () => api("/visibility-groups") });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const [newName, setNewName] = useState("");
  const save = async (g: any) => {
    await api(`/visibility-groups/${g.id}`, { method: "PUT", json: { name: g.name, rules: g.rules } });
    qc.invalidateQueries({ queryKey: ["vgroups"] });
  };
  const assign = async (uid: string, gid: string) => {
    await api(`/users/${uid}`, { method: "PATCH", json: { visibility_group_id: gid || null } });
    qc.invalidateQueries({ queryKey: ["users"] });
  };
  if (!q.data) return null;
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">مجوز مشاهده <Info text="تعیین می‌کند هر کاربر کدام معاملات، کارت‌ها، اشخاص و شرکت‌ها را ببیند. مالک همیشه همه را می‌بیند." /></h1>
      {q.data.groups.map((g: any) => (
        <Card key={g.id}>
          <h2 className="mb-3 font-bold">{g.name}</h2>
          <div className="grid gap-3 md:grid-cols-4">
            {q.data.entities.map((e: string) => (
              <label key={e} className="text-sm">{ENT[e]}
                <Select className="mt-1 w-full" value={g.rules[e]} onChange={(ev) => save({ ...g, rules: { ...g.rules, [e]: ev.target.value } })}>
                  {Object.entries(q.data.levels).map(([k, l]) => <option key={k} value={k}>{l as string}</option>)}
                </Select>
              </label>
            ))}
          </div>
          <p className="mt-3 text-sm text-hint">اعضا: {(users.data ?? []).filter((u: any) => u.visibility_group_id === g.id && !u.deleted_at).map((u: any) => u.full_name).join("، ") || "—"}</p>
        </Card>
      ))}
      <Card>
        <h2 className="mb-2 font-bold">عضویت کاربران</h2>
        {(users.data ?? []).filter((u: any) => !u.deleted_at).map((u: any) => (
          <div key={u.id} className="flex items-center justify-between border-t py-2 text-sm">
            <span>{u.full_name}</span>
            <Select value={u.visibility_group_id ?? ""} onChange={(e) => assign(u.id, e.target.value)}>
              <option value="">بدون گروه (فقط موارد خودش)</option>
              {q.data.groups.map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}
            </Select>
          </div>
        ))}
        <div className="mt-3 flex gap-2">
          <Input placeholder="نام گروه جدید" value={newName} onChange={(e) => setNewName(e.target.value)} />
          <Button onClick={async () => { await api("/visibility-groups", { method: "POST", json: { name: newName, rules: {} } }); setNewName(""); qc.invalidateQueries({ queryKey: ["vgroups"] }); }}>افزودن گروه</Button>
        </div>
      </Card>
    </div>
  );
}
