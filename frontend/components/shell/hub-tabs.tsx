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
    <nav aria-label={`بخش‌های ${hub.title}`} className="-mt-2 mb-5 flex items-center gap-1 overflow-x-auto overflow-y-hidden border-b border-line">
      {tabs.map((t) => {
        const on = t.href === path;
        return (
          <Link key={t.href} href={t.href} ref={on ? current : undefined} aria-current={on ? "page" : undefined}
            className={cn("-mb-px inline-flex min-h-10 shrink-0 items-center gap-2 border-b-2 px-3 text-sm transition", on ? "border-accent font-bold text-brand" : "border-transparent text-hint hover:text-text")}>
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
