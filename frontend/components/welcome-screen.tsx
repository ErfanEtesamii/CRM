"use client";
// Welcome screen: shown once per browser tab when the CRM is opened, with a time-of-day greeting and a clock.
// The artwork is light in both themes, so the colours here are fixed and do not follow the theme tokens.
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import localFont from "next/font/local";
import dayjs from "dayjs";
import { MONTHS, TZ, WEEKDAYS } from "@/lib/jalali"; // also registers the jalali and timezone plugins
import { faDigits } from "@/lib/fa";

// bundled with the app (OFL licence next to the file), so the server needs no extra package or CDN
const lalezar = localFont({ src: "./fonts/lalezar.woff2", weight: "400", display: "swap" });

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

  const jalali = now.calendar("jalali");
  const today = `${WEEKDAYS[(now.day() + 1) % 7]}، ${faDigits(jalali.date())} ${MONTHS[jalali.month()]} ${faDigits(jalali.year())}`;
  const [hours, minutes] = now.format("HH:mm").split(":");

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="welcome-greeting" className="fixed inset-0 z-[200] overflow-hidden bg-[#f3ece1] text-[#08463f] print:hidden">
      <picture>
        <source media="(max-aspect-ratio: 1/1)" srcSet="/welcome/welcome-9x16.webp" />
        <source media="(max-aspect-ratio: 3/2)" srcSet="/welcome/welcome-4x3.webp" />
        <source media="(min-aspect-ratio: 2/1)" srcSet="/welcome/welcome-21x9.webp" />
        <img src="/welcome/welcome-16x9.webp" alt="" fetchPriority="high" className="absolute inset-0 h-full w-full object-cover object-left-bottom" />
      </picture>

      <div className="absolute inset-x-4 top-[max(1.25rem,calc(env(safe-area-inset-top)+1rem),5vh)] text-center [text-shadow:0_0_18px_#fff9ee,0_0_6px_#fff9ee] sm:left-auto sm:right-[max(1.25rem,4vw)]">
        <p id="welcome-greeting" className={`${lalezar.className} text-[clamp(1.75rem,3.4vmin+0.6rem,3.25rem)] leading-snug`}>
          {greetingFor(now.hour())}{name ? `، ${name}` : ""}
        </p>
        <p className={`${lalezar.className} text-[clamp(1.1rem,1.6vmin+0.6rem,1.6rem)] leading-normal`}>{today}</p>
        <time dateTime={now.format()} aria-label={faDigits(`${hours}:${minutes}`)} dir="ltr"
          className={`${lalezar.className} mt-2 flex items-center justify-center gap-[0.14em] text-[clamp(4rem,12vmin,8.5rem)] leading-none`}>
          {/* the key makes a changed number mount again, which replays the entry animation */}
          <span key={`h${hours}`} aria-hidden className="welcome-tick">{faDigits(hours)}</span>
          <span aria-hidden className="welcome-colon flex flex-col gap-[0.2em] pb-[0.08em]">
            <i className="h-[0.11em] w-[0.11em] rounded-full bg-[#c9a24b]" />
            <i className="h-[0.11em] w-[0.11em] rounded-full bg-[#c9a24b]" />
          </span>
          <span key={`m${minutes}`} aria-hidden className="welcome-tick">{faDigits(minutes)}</span>
        </time>
      </div>

      <button type="button" autoFocus onClick={close}
        className="absolute bottom-[max(1.5rem,calc(env(safe-area-inset-bottom)+1rem),5vh)] right-[max(1.25rem,4vw)] min-h-12 rounded-full border border-[#c9a24b] bg-[#fbf7ef] px-8 text-base font-bold text-[#08463f] shadow-lg transition hover:bg-[#f1e6cd] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#fbf7ef]">
        ورود به سامانه
      </button>
    </div>
  );
}
