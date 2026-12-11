"use client";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import DocWorkspace from "@/components/billing/doc-workspace";

export default function DocPage() {
  const { kind, id } = useParams<{ kind: string; id: string }>();
  const router = useRouter();
  const k = kind === "invoices" ? "invoice" : "quote";
  return (
    <div className="space-y-3">
      <Link href="/finance" className="text-sm text-brand hover:underline">← صورت‌های مالی</Link>
      <DocWorkspace key={id} kind={k} id={id} onOpen={(nk, nid) => router.push(`/finance/${nk === "invoice" ? "invoices" : "quotes"}/${nid}`)} />
    </div>
  );
}
