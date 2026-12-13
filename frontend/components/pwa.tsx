"use client";
// Registers the service worker and shows the install prompt once (dismissal is remembered for 30 days).
import { useEffect, useState } from "react";

export default function Pwa() {
  const [evt, setEvt] = useState<any>(null);
  useEffect(() => {
    if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) navigator.serviceWorker?.register("/sw.js").catch(() => {});
    const on = (e: Event) => { e.preventDefault(); try { if (Date.now() - Number(localStorage.getItem("pwa.dismissed") || 0) < 30 * 864e5) return; } catch { /* */ } setEvt(e); };
    window.addEventListener("beforeinstallprompt", on);
    return () => window.removeEventListener("beforeinstallprompt", on);
  }, []);
  if (!evt) return null;
  const close = () => { try { localStorage.setItem("pwa.dismissed", String(Date.now())); } catch { /* */ } setEvt(null); };
  return (
    <div role="dialog" aria-label="نصب برنامه" className="fixed bottom-20 right-4 z-50 flex items-center gap-3 rounded-xl border border-line bg-card2 lg:bottom-4 px-4 py-3 text-sm text-text shadow-lg print:hidden">
      <span>فراز CRM را روی گوشی یا رایانه نصب کنید.</span>
      <button className="min-h-9 rounded-md bg-accent px-3 font-bold text-on-accent" onClick={async () => { evt.prompt(); await evt.userChoice.catch(() => {}); setEvt(null); }}>نصب</button>
      <button aria-label="بستن" onClick={close}>✕</button>
    </div>);
}
