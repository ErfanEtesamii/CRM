"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { cn } from "@/components/ui";
import { hubOf } from "./hubs";

export default function HubTabs({ permissions }: { permissions?: string[] }) {
  const path = usePathname();
  const hub = hubOf(path);
  const current = useRef<HTMLAnchorElement>(null);
  // on a phone the bar scrolls sideways; keep the open tab in sight
  useEffect(() => { current.current?.scrollIntoView({ block: "nearest", inline: "center" }); }, [path, permissions]);
  if (!hub) return null;
  const admin = !!permissions?.includes("settings.manage");
  const tabs = hub.tabs.filter((t) => !t.admin || admin || t.href === path);
  if (tabs.length < 2) return null;
  return (
    <nav aria-label={`بخش‌های ${hub.title}`} className="mb-4 flex items-center gap-2 overflow-x-auto rounded-2xl md:flex-wrap border border-line bg-card p-1.5 shadow-sm">
      <span className="hidden shrink-0 items-center gap-2 border-l border-line pe-2 ps-2 text-sm font-extrabold md:flex">
        <hub.icon size={17} className="text-accent" aria-hidden />{hub.title}
      </span>
      {tabs.map((t) => {
        const on = t.href === path;
        return (
          <Link key={t.href} href={t.href} ref={on ? current : undefined} aria-current={on ? "page" : undefined}
            className={cn("flex min-h-10 shrink-0 items-center gap-2 rounded-xl px-3 text-sm transition", on ? "bg-brand font-bold text-brand-on shadow-md" : "text-hint hover:bg-ov hover:text-text")}>
            <t.icon size={15} aria-hidden />{t.label}
          </Link>
        );
      })}
    </nav>
  );
}
