"use client";
// «شخصی‌سازی منو»: each user hides the menu items they never use and reorders the rest inside each group.
import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Eye, EyeOff, Lock, RotateCcw } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Modal, cn, useToast } from "@/components/ui";
import { LOCKED, NAV_GROUPS, type MenuPrefs } from "@/components/nav";

export default function MenuCustomizer({ open, onClose, prefs }: { open: boolean; onClose: () => void; prefs?: MenuPrefs | null }) {
  const qc = useQueryClient(); const toast = useToast();
  const [hidden, setHidden] = useState<string[]>([]);
  const [order, setOrder] = useState<Record<string, string[]>>({});
  useEffect(() => {
    if (!open) return;
    setHidden(prefs?.hidden ?? []);
    const o: Record<string, string[]> = {};
    for (const g of NAV_GROUPS) {
      const saved = prefs?.order?.[g.key] ?? [];
      o[g.key] = [...saved.filter((h) => g.items.some((i) => i.href === h)), ...g.items.map((i) => i.href).filter((h) => !saved.includes(h))];
    }
    setOrder(o);
  }, [open, prefs]);
  const save = useMutation({
    mutationFn: (menu: MenuPrefs) => api("/auth/me/settings", { method: "PATCH", json: { menu } }),
    onSuccess: () => { toast.success("منو ذخیره شد"); qc.invalidateQueries({ queryKey: ["me"] }); onClose(); },
    onError: (e: any) => toast.error(e.message),
  });
  const move = (g: string, i: number, d: number) => setOrder((o) => { const l = [...o[g]]; const j = i + d; if (j < 0 || j >= l.length) return o; [l[i], l[j]] = [l[j], l[i]]; return { ...o, [g]: l }; });
  const toggle = (h: string) => setHidden((x) => (x.includes(h) ? x.filter((y) => y !== h) : [...x, h]));
  return (
    <Modal open={open} onClose={onClose} title="شخصی‌سازی منو">
      <p className="mb-3 text-sm text-hint">مواردی را که استفاده نمی‌کنید پنهان کنید و ترتیب بقیه را عوض کنید. فقط منوی خودتان تغییر می‌کند.</p>
      <div className="max-h-[60vh] space-y-3 overflow-y-auto pe-1">
        {NAV_GROUPS.map((g) => (
          <section key={g.key}>
            <h3 className="mb-1 text-xs font-extrabold text-hint">{g.label}</h3>
            <ul className="divide-y divide-line rounded-xl border border-line">
              {(order[g.key] ?? []).map((h, i, arr) => {
                const it = g.items.find((x) => x.href === h)!; if (!it) return null;
                const off = hidden.includes(h); const locked = LOCKED.has(h);
                return (
                  <li key={h} className={cn("flex items-center gap-2 px-2.5 py-1.5", off && "opacity-50")}>
                    <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-ov" aria-hidden><it.icon size={15} /></span>
                    <span className="flex-1 text-sm">{it.label}</span>
                    <button aria-label="بالا" disabled={i === 0} onClick={() => move(g.key, i, -1)} className="flex h-7 w-7 items-center justify-center rounded-md text-hint hover:bg-ov disabled:opacity-30"><ArrowUp size={14} /></button>
                    <button aria-label="پایین" disabled={i === arr.length - 1} onClick={() => move(g.key, i, 1)} className="flex h-7 w-7 items-center justify-center rounded-md text-hint hover:bg-ov disabled:opacity-30"><ArrowDown size={14} /></button>
                    {locked ? <span className="flex h-7 w-7 items-center justify-center text-hint" title="همیشه نمایش داده می‌شود"><Lock size={13} aria-hidden /></span>
                      : <button aria-label={off ? "نمایش" : "پنهان"} aria-pressed={!off} onClick={() => toggle(h)} className={cn("flex h-7 w-7 items-center justify-center rounded-md hover:bg-ov", off ? "text-hint" : "text-brand")}>{off ? <EyeOff size={15} /> : <Eye size={15} />}</button>}
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>
      <div className="mt-4 flex items-center gap-2">
        <Button variant="ghost" onClick={() => save.mutate({ hidden: [], order: {} })}><RotateCcw size={15} aria-hidden /> پیش‌فرض</Button>
        <span className="flex-1" />
        <Button variant="ghost" onClick={onClose}>انصراف</Button>
        <Button loading={save.isPending} onClick={() => save.mutate({ hidden, order })}>ذخیره</Button>
      </div>
    </Modal>
  );
}
