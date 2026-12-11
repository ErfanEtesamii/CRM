"use client";
// Global search («دیداریاب»): debounce 200 ms, shortcut "/". Providers are added by later modules.
import { useEffect, useRef, useState } from "react";
import { Search } from "lucide-react";
import { api } from "@/lib/api";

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
    <div className="relative w-full max-w-md">
      <Search size={16} className="absolute right-3 top-2.5 text-stone-400" aria-hidden />
      <input ref={ref} value={q} onChange={(e) => setQ(e.target.value)} aria-label="جستجو"
        placeholder="جستجو در همه‌جا (کلید /)"
        className="w-full rounded-lg border border-stone-300 bg-stone-50 py-2 pr-9 pl-3 text-sm dark:border-stone-700 dark:bg-stone-800" />
      {q.trim().length >= 2 && (
        <div className="absolute top-11 z-40 w-full rounded-xl border bg-white p-2 shadow-xl dark:bg-stone-900">
          {groups.length === 0 ? (
            <p className="p-3 text-sm text-stone-500">نتیجه‌ای پیدا نشد.</p>
          ) : groups.map(([type, hits]) => (
            <div key={type} className="mb-2">
              {hits.map((h) => (
                <a key={h.id} href={h.link} className="block rounded px-2 py-1 text-sm hover:bg-stone-100">
                  {h.title} <span className="text-xs text-stone-400">{h.subtitle}</span>
                </a>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
