"use client";
// The artwork and the arched side panel shared by the welcome screen and the login page.
// The artwork is light in both themes, so the colours here are fixed and do not follow the theme tokens.
import { useEffect, useState, type ReactNode } from "react";
import localFont from "next/font/local";
import dayjs from "dayjs";
import { MONTHS, TZ, WEEKDAYS } from "@/lib/jalali"; // also registers the jalali and timezone plugins
import { faDigits } from "@/lib/fa";

// both fonts are bundled with the app (OFL licences next to the files), so the server needs no extra package or CDN
const nastaliq = localFont({ src: "./fonts/nastaliq.woff2", weight: "600", display: "swap" });
export const lalezar = localFont({ src: "./fonts/lalezar.woff2", weight: "400", display: "swap" });

const greetingFor = (hour: number) => (hour >= 5 && hour < 12 ? "صبح بخیر" : hour >= 12 && hour < 19 ? "عصر بخیر" : "شب بخیر");

export default function WelcomeShell({ name, children }: { name?: string; children: ReactNode }) {
  // null until mounted: the login page is pre-rendered at build time, so the clock must start in the browser
  const [now, setNow] = useState<dayjs.Dayjs | null>(null);
  useEffect(() => {
    const tick = () => setNow(dayjs().tz(TZ));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, []);

  const jalali = now?.calendar("jalali");
  const today = now && jalali ? `${WEEKDAYS[(now.day() + 1) % 7]}، ${faDigits(jalali.date())} ${MONTHS[jalali.month()]} ${faDigits(jalali.year())}` : "";
  const [hours, minutes] = now ? now.format("HH:mm").split(":") : ["", ""];

  return (
    <div className="h-full overflow-y-auto bg-[#f3ece1] text-[#08463f]">
      <picture>
        <source media="(max-aspect-ratio: 1/1)" srcSet="/welcome/welcome-9x16.webp" />
        <source media="(max-aspect-ratio: 3/2)" srcSet="/welcome/welcome-4x3.webp" />
        <source media="(min-aspect-ratio: 2/1)" srcSet="/welcome/welcome-21x9.webp" />
        <img src="/welcome/welcome-16x9.webp" alt="" fetchPriority="high" className="fixed inset-0 h-full w-full object-cover object-left-bottom" />
      </picture>

      {/* dir=rtl: "start" is the right side, so the panel sits opposite the vase */}
      <div className="relative flex min-h-full items-center justify-center p-4 sm:justify-start sm:pr-[5vw]">
        <div className="w-full max-w-[25rem] rounded-[50%_50%_1.75rem_1.75rem/6.5rem_6.5rem_1.75rem_1.75rem] border border-[#c9a24b] bg-[#fdfaf3]/80 p-2 shadow-[0_30px_60px_-30px_rgba(8,70,63,0.55)] backdrop-blur-md">
          <div className="rounded-[50%_50%_1.35rem_1.35rem/6rem_6rem_1.35rem_1.35rem] border border-[#c9a24b]/40 px-6 pb-7 pt-10 text-center sm:px-8">
            <div className={`${nastaliq.className} min-h-[7.5rem]`}>
              {now && <>
                <p id="welcome-greeting" className="text-[clamp(2rem,5vmin,2.75rem)] leading-[2.1]">{greetingFor(now.hour())}</p>
                {name && <p className="text-xl leading-[2.2] text-[#8a6a22]">{name}</p>}
              </>}
            </div>
            <time dateTime={now?.format()} aria-label={now ? faDigits(`${hours}:${minutes}`) : undefined} dir="ltr"
              className={`${lalezar.className} flex h-[1.1em] items-center justify-center gap-[0.14em] text-[clamp(3.75rem,11vmin,6.5rem)] leading-none`}>
              {now && <>
                {/* the key makes a changed number mount again, which replays the entry animation */}
                <span key={`h${hours}`} aria-hidden className="welcome-tick">{faDigits(hours)}</span>
                <span aria-hidden className="welcome-colon flex flex-col gap-[0.2em] pb-[0.08em]">
                  <i className="h-[0.11em] w-[0.11em] rounded-full bg-[#c9a24b]" />
                  <i className="h-[0.11em] w-[0.11em] rounded-full bg-[#c9a24b]" />
                </span>
                <span key={`m${minutes}`} aria-hidden className="welcome-tick">{faDigits(minutes)}</span>
              </>}
            </time>
            <p className={`${lalezar.className} min-h-8 text-xl`}>{today}</p>
            <div aria-hidden className="mx-auto my-5 h-px w-24 bg-[#c9a24b]" />
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}
