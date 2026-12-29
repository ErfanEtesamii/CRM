"use client";
// Welcome screen: shown once per browser tab when the CRM is opened by someone who is already logged in.
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import WelcomeShell, { lalezar } from "@/components/welcome-shell";

export const WELCOME_KEY = "faraz-welcome-seen";

function shouldShow(path: string) {
  if (/\/(print|label)(\/|$)/.test(path)) return false; // print pages must open directly
  if (navigator.webdriver) return false; // automated (e2e) browsers go straight to the page
  try { return sessionStorage.getItem(WELCOME_KEY) !== "1"; } catch { return true; }
}

export default function WelcomeScreen({ name }: { name?: string }) {
  const path = usePathname();
  // the app layout renders only on the client, so reading storage here is safe and avoids a flash of the page
  const [open, setOpen] = useState(() => shouldShow(path));

  const close = () => {
    try { sessionStorage.setItem(WELCOME_KEY, "1"); } catch { /* ignore */ }
    setOpen(false);
  };

  useEffect(() => {
    if (!open) return;
    // capture phase: app shortcuts must not react while the welcome screen covers the page
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || /^F\d+$/.test(e.key)) return;
      e.stopPropagation();
      if (e.key === "Enter" || e.key === "Escape" || e.key === " ") { e.preventDefault(); close(); }
      if (e.key === "Tab") e.preventDefault(); // the button is the only control
    };
    window.addEventListener("keydown", onKey, true);
    return () => { window.removeEventListener("keydown", onKey, true); };
  }, [open]);

  if (!open) return null;

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="welcome-greeting" className="fixed inset-0 z-[200] print:hidden">
      <WelcomeShell name={name}>
        <button type="button" autoFocus onClick={close}
          className={`${lalezar.className} min-h-12 w-full rounded-full border border-[#c9a24b] bg-[#08463f] text-xl text-[#fbf7ef] transition hover:bg-[#0b5a51] focus-visible:outline focus-visible:outline-2 focus-visible:rounded-full focus-visible:outline-offset-4 focus-visible:outline-[#08463f]`}>
          ورود به سامانه
        </button>
      </WelcomeShell>
    </div>
  );
}
