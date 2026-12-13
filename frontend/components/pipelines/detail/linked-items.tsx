"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { X } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Card as Box, Input } from "@/components/ui";
import { KIND, type Kind } from "@/lib/pipelines";

const TONE: Record<string, "brand" | "green" | "red" | "stone"> = { open: "brand", won: "green", lost: "red", closed: "stone" };

function LinkAdd({ onAdd }: { onAdd: (id: string) => void }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) return setHits([]);
    const t = setTimeout(async () => {
      const [a, b] = await Promise.all(["deal", "case"].map((k) => api("/items/query", { method: "POST", json: { kind: k, q, size: 4 } }).catch(() => ({ items: [] }))));
      setHits([...a.items, ...b.items].filter((x: any) => x.id));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <div className="relative">
      <Input placeholder="+ وصل کردن معامله یا کارت (عنوان یا شماره)" value={q} onChange={(e) => setQ(e.target.value)} className="py-1" aria-label="وصل کردن مورد" />
      {hits.length > 0 && (
        <ul className="absolute z-10 mt-1 w-full rounded-lg border bg-card shadow ">
          {hits.map((h) => <li key={h.id}><button className="w-full p-2 text-right hover:bg-ov" onClick={() => { onAdd(h.id); setQ(""); }}>{KIND[h.kind as Kind].one}: {h.title} #{faDigits(h.number)}</button></li>)}
        </ul>
      )}
    </div>
  );
}

export default function LinkedItems({ kind, links, onAdd, onRemove }: {
  kind: Kind; links: any[]; onAdd: (id: string) => void; onRemove: (linkId: string) => void;
}) {
  return (
    <Box className="space-y-2 text-sm">
      <p className="font-medium">{kind === "deal" ? "کارت‌های مرتبط" : "موارد مرتبط"}</p>
      {links.map((l: any) => (
        <div key={l.id} className="flex items-center justify-between">
          <Link href={`${KIND[l.kind as Kind].base}/${l.id}`} className="text-brand">{l.title}</Link>
          <span className="flex items-center gap-2"><Badge tone={TONE[l.status]}>{l.status_label}</Badge>
            <button aria-label="حذف ارتباط" onClick={() => onRemove(l.id)}><X size={12} /></button></span>
        </div>
      ))}
      <LinkAdd onAdd={onAdd} />
    </Box>
  );
}
