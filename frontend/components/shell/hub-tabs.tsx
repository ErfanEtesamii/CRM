"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { cn } from "@/components/ui";
import { hubOf } from "./hubs";

/** The one row at the top of a panel: its name, its tabs, and (portalled in by the page) its main buttons. */
export default function HubTabs({ permissions }: { permissions?: string[] }) {
  const path = usePathname();
  const hub = hubOf(path);
  const current = useRef<HTMLAnchorElement>(null);
  // on a phone the bar scrolls sideways; keep the open tab in sight
  useEffect(() => { current.current?.scrollIntoView({ block: "nearest", inline: "center" }); }, [path, permissions]);
  if (!hub) return null;
  const admin = !!permissions?.includes("settings.manage");
  const tabs = hub.tabs.filter((t) => !t.admin || admin || t.href === path);
  return (
    <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line">
      <p aria-hidden className="shrink-0 pb-2 text-lg font-bold">{hub.title}</p>
      <nav aria-label={`بخش‌های ${hub.title}`} className="order-3 flex w-full min-w-0 overflow-x-auto md:order-none md:w-auto md:flex-1">
        {tabs.map((t) => {
          const on = t.href === path;
          return (
            <Link key={t.href} href={t.href} ref={on ? current : undefined} aria-current={on ? "page" : undefined}
              className={cn("-mb-px flex min-h-10 shrink-0 items-center whitespace-nowrap border-b-2 px-3 text-sm transition", on ? "border-accent font-bold text-text" : "border-transparent text-hint hover:text-text")}>
              {t.label}
            </Link>
          );
        })}
      </nav>
      <div id="hub-actions" className="ms-auto flex shrink-0 flex-wrap items-center gap-2 pb-2 empty:hidden" />
    </div>
  );
}
