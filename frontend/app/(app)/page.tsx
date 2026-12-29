"use client";
// Home: the first page after login. The artwork fills the screen beside the side panel, with a greeting on top.
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import dayjs from "dayjs";
import { api } from "@/lib/api";
import { TZ, todayText } from "@/lib/jalali";

const greetingFor = (hour: number) => (hour >= 5 && hour < 12 ? "صبح بخیر" : hour >= 12 && hour < 19 ? "عصر بخیر" : "شب بخیر");

export default function Home() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  // the page stays open for hours, so the greeting and the date follow the clock
  const [now, setNow] = useState(() => dayjs().tz(TZ));
  useEffect(() => {
    const timer = setInterval(() => setNow(dayjs().tz(TZ)), 60_000);
    return () => clearInterval(timer);
  }, []);

  return (
    <>
      <picture>
        <source media="(max-aspect-ratio: 1/1)" srcSet="/welcome/welcome-9x16.webp" />
        <source media="(max-aspect-ratio: 3/2)" srcSet="/welcome/welcome-4x3.webp" />
        <source media="(min-aspect-ratio: 2/1)" srcSet="/welcome/welcome-21x9.webp" />
        <img src="/welcome/welcome-16x9.webp" alt="" fetchPriority="high" className="pointer-events-none fixed inset-0 -z-10 h-full w-full object-cover object-left-bottom" />
      </picture>
      {/* the artwork is light in both themes, so this colour is fixed */}
      <div className="w-fit max-w-full rounded-2xl bg-[#fdfaf3]/75 px-6 py-3 text-center text-[#08463f] backdrop-blur-sm">
        <h1 className="text-xl font-extrabold">{greetingFor(now.hour())}{me.data?.full_name && `، ${me.data.full_name}`}</h1>
        <p className="text-sm font-bold">{todayText(now)}</p>
      </div>
    </>
  );
}
