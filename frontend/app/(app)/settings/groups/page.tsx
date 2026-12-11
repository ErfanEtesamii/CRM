"use client";
// Person / company groups (گروه‌بندی) management.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Button, Card, Input } from "@/components/ui";

export default function GroupsPage() {
  const qc = useQueryClient();
  const [entity, setEntity] = useState<"person" | "company">("person");
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const list = useQuery({ queryKey: ["contact-groups", entity], queryFn: () => api(`/contact-groups?entity=${entity}`) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["contact-groups", entity] });
  async function add() {
    try { await api("/contact-groups", { method: "POST", json: { entity, name } }); setName(""); refresh(); } catch (e) { setErr((e as ApiError).message); }
  }
  return (
    <div className="max-w-xl space-y-4">
      <div className="flex items-center gap-3">
        <h1 className="text-xl font-bold">گروه‌بندی</h1>
        <div className="flex rounded-lg border p-0.5 text-sm">
          {(["person", "company"] as const).map((e) => <button key={e} onClick={() => setEntity(e)} className={`rounded-md px-3 py-1 ${entity === e ? "bg-brand text-white" : ""}`}>{e === "person" ? "اشخاص" : "شرکت‌ها"}</button>)}
        </div>
      </div>
      <Card className="flex gap-2"><Input placeholder="نام گروه جدید" value={name} onChange={(e) => setName(e.target.value)} aria-label="نام گروه جدید" /><Button onClick={add} disabled={name.trim().length < 2}>افزودن</Button></Card>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      <Card className="p-0">
        {(list.data ?? []).map((g: any) => (
          <div key={g.id} className="flex items-center justify-between border-t p-3 text-sm first:border-t-0">
            <span>{g.name} <span className="text-stone-500">({faDigits(g.count)} عضو)</span></span>
            <Button variant="ghost" onClick={async () => { if (confirm(`گروه «${g.name}» حذف شود؟ اعضا حذف نمی‌شوند.`)) { await api(`/contact-groups/${g.id}`, { method: "DELETE" }); refresh(); } }}>حذف</Button>
          </div>
        ))}
      </Card>
    </div>
  );
}
