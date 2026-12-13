"use client";
import { useState } from "react";
import Link from "next/link";
import { X } from "lucide-react";
import { Card as Box, Select } from "@/components/ui";
import { PersonPicker } from "./pickers";
import { KIND, type Kind } from "@/lib/pipelines";

function InvolvedAdd({ onAdd }: { onAdd: (pid: string, role: string | null) => void }) {
  const [role, setRole] = useState("");
  return (
    <div className="flex gap-1">
      <Select className="py-1 text-xs" value={role} onChange={(e) => setRole(e.target.value)} aria-label="نقش">
        <option value="">نقش…</option><option>تصمیم‌گیرنده</option><option>تحویل‌گیرنده</option><option>کارشناس خرید</option><option>پرداخت‌کننده</option>
      </Select>
      <div className="flex-1"><PersonPicker onPick={(pid) => onAdd(pid, role || null)} placeholder="+ افزودن شخص" /></div>
    </div>
  );
}

export default function InvolvedPeople({ kind, people, onAdd, onRemove }: {
  kind: Kind; people: any[]; onAdd: (pid: string, role: string | null) => void; onRemove: (pid: string) => void;
}) {
  return (
    <Box className="space-y-2 text-sm">
      <p className="font-medium">افراد درگیر در {KIND[kind].one}</p>
      {people.map((p: any) => (
        <div key={p.person_id} className="flex items-center justify-between">
          <Link href={`/people/${p.person_id}`} className="text-brand">{p.name}</Link>
          <span className="flex items-center gap-2 text-xs text-hint">{p.role}<button aria-label="حذف" onClick={() => onRemove(p.person_id)}><X size={12} /></button></span>
        </div>
      ))}
      <InvolvedAdd onAdd={onAdd} />
    </Box>
  );
}
