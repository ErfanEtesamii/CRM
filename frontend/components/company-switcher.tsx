"use client";
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Building2, Check, ChevronsUpDown, Loader2 } from "lucide-react";
import { api, setTokens } from "@/lib/api";
import { cn } from "@/components/ui";

const LOGO = "url(/logo-faraz.png) center / contain no-repeat";

/** The sidebar logo, doubling as a switcher when the signed-in email has an account in more than one
   company (SPEC «تغییر شرکت»): one click re-issues tokens scoped to that company and reloads. */
export default function CompanySwitcher({ collapsed, subtitle }: { collapsed?: boolean; subtitle?: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const q = useQuery({ queryKey: ["auth", "companies"], queryFn: () => api("/auth/companies"), staleTime: 60_000 });
  const list: any[] = q.data ?? [];
  const current = list.find((c) => c.is_current);
  const multi = list.length > 1;

  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  async function switchTo(tenantId: string) {
    setBusy(tenantId);
    try {
      const r = await api(`/auth/switch-company/${tenantId}`, { method: "POST" });
      setTokens(r.access_token, r.refresh_token);
      location.href = "/";
    } catch {
      setBusy(null);
    }
  }

  const name = current?.tenant_name ?? "فرازهنر";
  const isFaraz = name.replace(/[\s\u200c]/g, "").includes("فرازهنر");
  return (
    <div className={cn("relative", collapsed && "flex justify-center")} ref={ref}>
      <button onClick={() => multi && setOpen(!open)} title={multi ? "تغییر شرکت" : undefined}
        className={cn("flex h-[64px] w-full items-center gap-3 border-b border-rail-hover px-5 text-right transition",
          collapsed && "justify-center px-0", multi && "hover:bg-rail-hover/60")}>
        {isFaraz ? (
          <>
            {/* the logo is one dark green; as a mask it takes the rail's light colour and stays readable */}
            <span role="img" aria-label={name} className="h-12 w-9 shrink-0 bg-rail-fg" style={{ mask: LOGO, WebkitMask: LOGO }} />
            {!collapsed && (
              <div className="min-w-0 flex-1 leading-tight">
                <div className="truncate text-base font-extrabold text-rail-fg">{name}</div>
                {subtitle && <div className="truncate text-xs">{subtitle}</div>}
              </div>
            )}
          </>
        ) : (
          <>
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-rail-on text-xl font-black text-rail-fg" aria-hidden>{name.trim()[0]}</span>
            {!collapsed && (
              <div className="min-w-0 flex-1 leading-tight">
                <div className="truncate text-base font-extrabold text-rail-fg">{name}</div>
                {subtitle && <div className="truncate text-xs">{subtitle}</div>}
              </div>
            )}
          </>
        )}
        {!collapsed && multi && <ChevronsUpDown size={15} className="shrink-0 text-rail-text opacity-60" />}
      </button>
      {open && multi && (
        <div className="absolute right-3 top-[64px] z-40 w-64 overflow-hidden rounded-xl border border-line bg-card py-1.5 text-text shadow-2xl animate-in fade-in zoom-in-95 duration-150">
          <div className="px-3 pb-1.5 pt-1 text-[11px] font-bold text-hint">تغییر شرکت</div>
          {list.map((c) => (
            <button key={c.tenant_id} disabled={!!busy} onClick={() => !c.is_current && switchTo(c.tenant_id)}
              className={cn("flex w-full items-center gap-2.5 px-3 py-2 text-sm transition hover:bg-ov", c.is_current && "bg-brand-soft")}>
              <Building2 size={15} className={c.is_current ? "text-brand" : "text-hint"} />
              <span className={cn("flex-1 truncate text-right", c.is_current && "font-bold text-brand")}>{c.tenant_name}</span>
              {busy === c.tenant_id ? <Loader2 size={14} className="animate-spin text-hint" /> : c.is_current && <Check size={14} className="text-brand" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
