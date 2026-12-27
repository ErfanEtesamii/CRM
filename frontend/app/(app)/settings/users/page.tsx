"use client";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Badge, Button, Card, Input, Label, Modal, Select } from "@/components/ui";

export default function UsersPage() {
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api("/roles") });
  const [invite, setInvite] = useState(false);
  const [deact, setDeact] = useState<any>(null);
  const [pwUser, setPwUser] = useState<any>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["users"] });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">کاربران</h1>
        <Button onClick={() => setInvite(true)}>دعوت کاربر</Button>
      </div>
      <Card className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="bg-card text-hint ">
            <tr>{["نام", "ایمیل", "نقش", "کد", "آخرین ورود", "وضعیت", ""].map((h) => <th key={h} className="p-3 text-right font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {(users.data ?? []).map((u: any) => (
              <tr key={u.id} className="border-t">
                <td className="p-3">{u.full_name}</td>
                <td className="p-3 ltr text-left">{u.email}</td>
                <td className="p-3">
                  <Select aria-label={`نقش ${u.full_name}`} value={u.role.id} onChange={async (e) => {
                    try { await api(`/users/${u.id}`, { method: "PATCH", json: { role_id: e.target.value } }); }
                    catch (er) { alert(er instanceof ApiError ? er.message : "خطا"); }
                    refresh();
                  }}>
                    {(roles.data ?? [u.role]).map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </Select>
                </td>
                <td className="p-3">{faDigits(u.code)}</td>
                <td className="p-3">{u.last_login_at ? ago(u.last_login_at) : "هرگز"}</td>
                <td className="p-3">{u.is_active ? <Badge tone="green">فعال</Badge> : <Badge>غیرفعال</Badge>}</td>
                <td className="p-3">
                  <Button variant="ghost" onClick={() => setPwUser(u)}>تعیین رمز</Button>
                  {u.is_active ? (
                    <Button variant="ghost" onClick={() => setDeact(u)}>غیرفعال کردن</Button>
                  ) : (
                    <Button variant="ghost" onClick={async () => { await api(`/users/${u.id}/activate`, { method: "POST" }); refresh(); }}>فعال کردن</Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <InviteModal open={invite} onClose={() => setInvite(false)} roles={roles.data ?? []} onDone={refresh} />
      {pwUser && <PasswordModal user={pwUser} onClose={() => setPwUser(null)} />}
      {deact && <DeactivateWizard user={deact} users={users.data ?? []} onClose={() => setDeact(null)} onDone={refresh} />}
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

function DeactivateWizard({ user, users, onClose, onDone }: any) {
  const preview = useQuery({ queryKey: ["deact", user.id], queryFn: () => api(`/users/${user.id}/deactivation-preview`) });
  const [target, setTarget] = useState("");
  const [err, setErr] = useState("");
  const items = Object.entries(preview.data ?? {}) as [string, any][];
  const total = items.reduce((s, [, v]) => s + v.count, 0);
  async function go() {
    try {
      await api(`/users/${user.id}/deactivate`, { method: "POST", json: { target_user_id: target || null } });
      onDone(); onClose();
    } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  return (
    <Modal open onClose={onClose} title={`غیرفعال کردن ${user.full_name}`}>
      <div className="space-y-3 text-sm">
        {total === 0 ? <p>این کاربر هیچ مورد باز یا فعالیت برنامه‌ریزی‌شده‌ای ندارد.</p> : (
          <ul className="list-inside list-disc">{items.filter(([, v]) => v.count).map(([k, v]) => <li key={k}>{v.label}: {faDigits(v.count)}</li>)}</ul>
        )}
        {total > 0 && (<div><Label>همه موارد به این کاربر منتقل شود</Label>
          <Select value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">انتخاب کنید</option>
            {users.filter((u: any) => u.is_active && u.id !== user.id).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
          </Select></div>)}
        <p className="text-hint">با غیرفعال شدن، همه نشست‌های این کاربر بسته می‌شود.</p>
        {err && <p className="text-danger">{err}</p>}
        <div className="flex gap-2"><Button variant="danger" onClick={go} disabled={total > 0 && !target}>غیرفعال شود</Button><Button variant="ghost" onClick={onClose}>انصراف</Button></div>
      </div>
    </Modal>
  );
}
