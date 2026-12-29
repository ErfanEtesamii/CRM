"use client";
import { Camera, Crown } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { Avatar, cn } from "@/components/ui";
import { squarePhoto } from "@/components/users/shared";

/** A staff member's photo; when `editable`, clicking it uploads a new one. */
export function Photo({ user, size, editable, onDone, className }: { user: any; size: number; editable: boolean; onDone: () => void; className?: string }) {
  const face = <Avatar name={user.full_name} id={user.id} size={size} />;
  if (!editable) return <span className={cn("shrink-0 rounded-full", className)}>{face}</span>;
  return (
    <label className={cn("group relative shrink-0 cursor-pointer rounded-full focus-within:ring-2 focus-within:ring-accent", className)} title="انتخاب عکس">
      {face}
      <span aria-hidden className="absolute -bottom-1 -end-1 flex h-5 w-5 items-center justify-center rounded-full bg-accent text-on-accent shadow-sm transition group-hover:scale-110"><Camera size={11} /></span>
      <input type="file" accept="image/*" className="sr-only" aria-label={`عکس ${user.full_name}`} onChange={async (e) => {
        const file = e.target.files?.[0]; e.target.value = "";
        if (!file) return;
        try {
          const body = new FormData();
          body.append("file", await squarePhoto(file), "avatar.jpg");
          await api(`/users/${user.id}/avatar`, { method: "POST", body }); onDone();
        } catch (er) { alert(er instanceof ApiError ? er.message : "این فایل عکس قابل خواندنی نیست"); }
      }} />
    </label>
  );
}

export function OwnerChip() {
  return <span className="inline-flex items-center gap-1.5 rounded-full bg-accent px-2 py-0.5 text-[11px] font-extrabold text-on-accent"><Crown size={11} aria-hidden />مالک سیستم</span>;
}
