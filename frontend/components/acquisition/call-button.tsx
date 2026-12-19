"use client";
// Phone button: with click-to-call set up for this user's extension it rings the office phone and dials the number
// (Didar «تماس با یک کلیک»); otherwise it is a normal tel: link.
import { useQuery } from "@tanstack/react-query";
import { Phone } from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "@/components/ui";

export default function CallButton({ number, size = 15, className = "p-1 hover:text-brand" }: { number: string; size?: number; className?: string }) {
  const toast = useToast();
  const q = useQuery<any>({ queryKey: ["can-dial"], queryFn: () => api("/acquisition/calls/can-dial"), staleTime: 300_000 });
  if (!q.data?.enabled) return <a href={`tel:${number}`} aria-label="تماس" className={className}><Phone size={size} /></a>;
  return (
    <button type="button" aria-label="تماس از تلفن شرکت" title={`تماس از داخلی ${q.data.extension}`} className={className}
      onClick={() => api("/acquisition/calls/dial", { method: "POST", json: { number } }).then(() => toast.success("تلفن شما زنگ می‌خورد؛ گوشی را بردارید")).catch((e) => toast.error(e.message))}>
      <Phone size={size} />
    </button>
  );
}
