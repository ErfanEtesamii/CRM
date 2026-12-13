"use client";
// Shared "search and pick a person/company" inputs, reused on the deal/case detail page and elsewhere.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Input } from "@/components/ui";

export function usePeopleSearch(q: string, path = "/people/query") {
  const [hits, setHits] = useState<any[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) return setHits([]);
    const t = setTimeout(() => api(path, { method: "POST", json: { q, size: 6 } }).then((r) => setHits(r.items.filter((x: any) => x.id))).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q, path]);
  return hits;
}

export function PersonPicker({ onPick, path = "/people/query", placeholder = "+ وصل کردن یک شخص" }: { onPick: (id: string) => void; path?: string; placeholder?: string }) {
  const [q, setQ] = useState("");
  const hits = usePeopleSearch(q, path);
  return (
    <div className="relative">
      <Input placeholder={placeholder} value={q} onChange={(e) => setQ(e.target.value)} className="py-1" aria-label={placeholder} />
      {hits.length > 0 && (
        <ul className="absolute z-10 mt-1 w-full rounded-lg border bg-card shadow ">
          {hits.map((h) => <li key={h.id}><button className="w-full p-2 text-right hover:bg-ov" onClick={() => { onPick(h.id); setQ(""); }}>{h.title}</button></li>)}
        </ul>
      )}
    </div>
  );
}

export function CompanyPicker({ onPick }: { onPick: (id: string) => void }) {
  return <PersonPicker onPick={onPick} path="/companies/query" placeholder="+ وصل کردن یک شرکت" />;
}
