"use client";
// Keyboard shortcuts (SPEC 13.1): `/` search (global-search.tsx), N new item, A new activity, G then D/A/P/C/R go to
// deals/activities/people/cases/reports, ? help, Esc closes dialogs. Ignored while typing in a field or when a modifier is held.
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

const GO: Record<string, string> = { d: "/deals", a: "/activities", p: "/people", c: "/cases", r: "/analytics/reports/incoming" };
const HELP: [string, string][] = [["/", "جستجوی سراسری"], ["N", "مورد تازه در صفحه‌ی فعلی"], ["A", "فعالیت تازه"], ["G سپس D", "معاملات"], ["G سپس A", "فعالیت‌ها"], ["G سپس P", "اشخاص"], ["G سپس C", "کارت‌ها"], ["G سپس R", "گزارش‌ها"], ["Esc", "بستن پنجره"], ["?", "این راهنما"]];

export default function Shortcuts() {
  const router = useRouter(); const [help, setHelp] = useState(false); const g = useRef(0);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (e.ctrlKey || e.metaKey || e.altKey || t?.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t?.tagName ?? "")) return;
      const k = e.key.toLowerCase();
      if (e.key === "Escape") return setHelp(false);
      if (e.key === "?") return setHelp((h) => !h);
      if (g.current && Date.now() - g.current < 1500 && GO[k]) { g.current = 0; e.preventDefault(); return router.push(GO[k]); }
      g.current = k === "g" ? Date.now() : 0;
      if (k === "n" || k === "a") {
        const ev = new CustomEvent(k === "n" ? "faraz:new" : "faraz:new-activity", { cancelable: true });
        window.dispatchEvent(ev);
        if (!ev.defaultPrevented) router.push(k === "n" ? `${location.pathname.startsWith("/cases") ? "/cases" : "/deals"}?new=1` : "/activities?new=1");   // no page handled it: go where it can be done
        e.preventDefault();
      }
    };
    const onHelp = () => setHelp(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener("faraz:help", onHelp);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("faraz:help", onHelp); };
  }, [router]);
  if (!help) return null;
  return (
    <div role="dialog" aria-label="میانبرهای صفحه‌کلید" className="fixed inset-0 z-50 grid place-items-center bg-scrim" onClick={() => setHelp(false)}>
      <div className="w-80 space-y-2 rounded-xl bg-card p-4 text-sm shadow-xl " onClick={(e) => e.stopPropagation()}>
        <h2 className="font-bold">میانبرهای صفحه‌کلید</h2>
        <dl className="space-y-1">{HELP.map(([k, v]) => <div key={k} className="flex justify-between"><dt className="font-mono text-xs" dir="ltr">{k}</dt><dd>{v}</dd></div>)}</dl>
      </div>
    </div>);
}
