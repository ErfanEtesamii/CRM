"use client";
// Global search («دیداریاب»): debounce 200 ms, shortcut "/". Providers are added by later modules.
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { SearchInput } from "@/components/ui";

export default function GlobalSearch() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Record<string, any[]>>({});
  const ref = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) {
        e.preventDefault();
        ref.current?.focus();
      }
      if (e.key === "Escape") { setQ(""); ref.current?.blur(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (q.trim().length < 2) { setRes({}); return; }
    const t = setTimeout(() => api(`/search?q=${encodeURIComponent(q)}`).then(setRes).catch(() => setRes({})), 200);
    return () => clearTimeout(t);
  }, [q]);

  const groups = Object.entries(res);
  return (
    <div className="relative w-full max-w-[220px]">
      <SearchInput ref={ref} value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} aria-label="جستجو"
        placeholder="جستجو" title="کلید /" className="[&_input]:!h-10 [&_input]:!rounded-xl" />
      {q.trim().length >= 2 && (
        <div className="absolute right-0 top-11 z-40 w-80 max-w-[80vw] rounded-xl border bg-card p-2 shadow-xl ">
          {groups.length === 0 ? (
            <p className="p-3 text-sm text-hint">نتیجه‌ای پیدا نشد.</p>
          ) : groups.map(([type, hits]) => (
            <div key={type} className="mb-2">
              {hits.map((h) => (
                <a key={h.id} href={h.link} className="block rounded px-2 py-1 text-sm hover:bg-ov">
                  {h.title} <span className="text-xs text-hint">{h.subtitle}</span>
                </a>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
