"use client";
// Welcome screen: shown once per browser tab when the CRM is opened, with a time-of-day greeting and a clock.
// The artwork is light in both themes, so the colours here are fixed and do not follow the theme tokens.
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import dayjs from "dayjs";
import { TZ } from "@/lib/jalali"; // also registers the dayjs timezone plugin
import { faDigits } from "@/lib/fa";

export const WELCOME_KEY = "faraz-welcome-seen";

const greetingFor = (hour: number) => (hour >= 5 && hour < 12 ? "صبح بخیر" : hour >= 12 && hour < 19 ? "عصر بخیر" : "شب بخیر");

function shouldShow(path: string) {
  if (/\/(print|label)(\/|$)/.test(path)) return false; // print pages must open directly
  if (navigator.webdriver) return false; // automated (e2e) browsers go straight to the page
  try { return sessionStorage.getItem(WELCOME_KEY) !== "1"; } catch { return true; }
}

export default function WelcomeScreen({ name }: { name?: string }) {
  const path = usePathname();
  // the app layout renders only on the client, so reading storage here is safe and avoids a flash of the page
  const [open, setOpen] = useState(() => shouldShow(path));
  const [now, setNow] = useState(() => dayjs().tz(TZ));

  const close = () => {
    try { sessionStorage.setItem(WELCOME_KEY, "1"); } catch { /* ignore */ }
    setOpen(false);
  };

  useEffect(() => {
    if (!open) return;
    const timer = setInterval(() => setNow(dayjs().tz(TZ)), 1000);
    // capture phase: app shortcuts must not react while the welcome screen covers the page
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || /^F\d+$/.test(e.key)) return;
      e.stopPropagation();
      if (e.key === "Enter" || e.key === "Escape" || e.key === " ") { e.preventDefault(); close(); }
      if (e.key === "Tab") e.preventDefault(); // the button is the only control
    };
    window.addEventListener("keydown", onKey, true);
    return () => { clearInterval(timer); window.removeEventListener("keydown", onKey, true); };
  }, [open]);

  if (!open) return null;

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="welcome-greeting" className="fixed inset-0 z-[200] overflow-hidden bg-[#f3ece1] text-[#08463f] print:hidden">
      <picture>
        <source media="(max-aspect-ratio: 1/1)" srcSet="/welcome/welcome-9x16.webp" />
        <source media="(max-aspect-ratio: 3/2)" srcSet="/welcome/welcome-4x3.webp" />
        <source media="(min-aspect-ratio: 2/1)" srcSet="/welcome/welcome-21x9.webp" />
        <img src="/welcome/welcome-16x9.webp" alt="" fetchPriority="high" className="absolute inset-0 h-full w-full object-cover object-left-bottom" />
      </picture>

      <div className="absolute right-[max(1.25rem,4vw)] top-[max(1.25rem,calc(env(safe-area-inset-top)+1rem),5vh)] text-right">
        <p id="welcome-greeting" className="text-[clamp(1.5rem,3.2vmin+0.5rem,2.75rem)] font-extrabold leading-snug">{greetingFor(now.hour())}</p>
        {name && <p className="max-w-[60vw] truncate text-[clamp(1rem,1.6vmin+0.4rem,1.5rem)] font-medium">{name}</p>}
        <time dateTime={now.format()} dir="ltr" className="mt-1 block text-[clamp(2.5rem,7vmin,5.5rem)] font-light tabular-nums leading-tight">{faDigits(now.format("HH:mm"))}</time>
      </div>

      <button type="button" autoFocus onClick={close}
        className="absolute bottom-[max(1.5rem,calc(env(safe-area-inset-bottom)+1rem),5vh)] right-[max(1.25rem,4vw)] min-h-12 rounded-full border border-[#c9a24b] bg-[#fbf7ef] px-8 text-base font-bold text-[#08463f] shadow-lg transition hover:bg-[#f1e6cd] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#fbf7ef]">
        ورود به سامانه
      </button>
    </div>
  );
}
