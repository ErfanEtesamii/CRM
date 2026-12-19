"use client";
// Active note hashtags as one-tap chips under the note box (settings → هشتگ یادداشت‌ها).
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { cn } from "@/components/ui";

export default function HashtagChips({ body, onAdd }: { body: string; onAdd: (tag: string) => void }) {
  const q = useQuery<any[]>({ queryKey: ["hashtags"], queryFn: () => api("/hashtags"), staleTime: 60_000 });
  const tags = (q.data ?? []).filter((t) => t.active);
  if (!tags.length) return null;
  return (
    <div className="flex flex-wrap gap-1" aria-label="هشتگ‌ها">
      {tags.map((t) => { const on = body.includes(`#${t.name}`); return (
        <button key={t.id} type="button" disabled={on} onClick={() => onAdd(t.name)}
          className={cn("rounded-full px-2 py-0.5 text-xs transition", on ? "bg-accent text-on-accent" : "bg-brand-soft text-brand hover:bg-accent hover:text-on-accent")}>#{t.name}</button>); })}
    </div>
  );
}
