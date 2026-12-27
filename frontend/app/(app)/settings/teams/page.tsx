"use client";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { Button, Card, Info, Input, Select } from "@/components/ui";

export default function TeamsPage() {
  const qc = useQueryClient();
  const teams = useQuery({ queryKey: ["teams"], queryFn: () => api("/teams") });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const [edit, setEdit] = useState<any>(null);
  const name = (id: string) => users.data?.find((u: any) => u.id === id)?.full_name ?? "—";
  async function save() {
    const body = { name: edit.name, manager_user_id: edit.manager_user_id || null, description: edit.description, members: edit.members };
    if (edit.id) await api(`/teams/${edit.id}`, { method: "PUT", json: body });
    else await api("/teams", { method: "POST", json: body });
    setEdit(null);
    qc.invalidateQueries({ queryKey: ["teams"] });
  }
  return (
    <div className="space-y-4">
      <div className="flex justify-between"><h1 className="text-xl font-bold">تیم‌ها</h1>
        <Button onClick={() => setEdit({ name: "", manager_user_id: "", description: "", members: [] })}>تیم جدید</Button></div>
      <div className="grid gap-4 md:grid-cols-2">
        {(teams.data ?? []).map((t: any) => (
          <Card key={t.id}>
            <div className="flex justify-between"><h2 className="font-bold">{t.name}</h2><Button variant="ghost" onClick={() => setEdit(t)}>ویرایش</Button></div>
            <p className="text-sm text-hint">{t.description}</p>
            <p className="mt-2 text-sm">مدیر: {name(t.manager_user_id)}</p>
            <ul className="mt-2 text-sm">{t.members.map((m: any) => <li key={m.user_id}>{name(m.user_id)} — وزن {faDigits(m.weight)}</li>)}</ul>
          </Card>
        ))}
      </div>
      {edit && (
        <Card className="space-y-3">
          <Input placeholder="نام تیم" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
          <Input placeholder="توضیحات" value={edit.description ?? ""} onChange={(e) => setEdit({ ...edit, description: e.target.value })} />
          <label className="block text-sm">مدیر تیم
            <Select className="mr-2" value={edit.manager_user_id ?? ""} onChange={(e) => setEdit({ ...edit, manager_user_id: e.target.value })}>
              <option value="">—</option>{(users.data ?? []).filter((u: any) => !u.deleted_at).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
            </Select></label>
          <p className="text-sm font-medium">اعضا <Info text="وزن در تخصیص خودکار نوبتی استفاده می‌شود؛ وزن ۲ یعنی دو برابر سهم." /></p>
          {(users.data ?? []).filter((u: any) => u.is_active).map((u: any) => {
            const m = edit.members.find((x: any) => x.user_id === u.id);
            return (
              <div key={u.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={!!m} onChange={(e) => setEdit({ ...edit, members: e.target.checked ? [...edit.members, { user_id: u.id, weight: 1 }] : edit.members.filter((x: any) => x.user_id !== u.id) })} />
                <span className="w-40">{u.full_name}</span>
                {m && <Input className="w-20" value={faDigits(m.weight)} aria-label="وزن"
                  onChange={(e) => setEdit({ ...edit, members: edit.members.map((x: any) => x.user_id === u.id ? { ...x, weight: Number(toAsciiDigits(e.target.value)) || 1 } : x) })} />}
              </div>
            );
          })}
          <div className="flex gap-2"><Button onClick={save}>ذخیره</Button><Button variant="ghost" onClick={() => setEdit(null)}>انصراف</Button></div>
        </Card>
      )}
    </div>
  );
}
