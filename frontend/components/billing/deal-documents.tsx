"use client";
// «ایجاد فاکتور یا پیش‌فاکتور» tab of the deal composer: create buttons and the deal's documents.
import { useState } from "react";
import Link from "next/link";
import { faDigits, money } from "@/lib/fa";
import { QUOTE_TONE } from "@/lib/billing";
import { Badge, Button } from "@/components/ui";
import DocWorkspace from "./doc-workspace";
import { useItemFinance } from "./payments-panel";
import WideModal from "./wide-modal";

export default function DealDocuments({ it, onChanged }: { it: any; onChanged: () => void }) {
  const fin = useItemFinance(it.id);
  const [open, setOpen] = useState<null | { kind: "quote" | "invoice"; id?: string }>(null);
  const docs = [...(fin.data?.quotes ?? []), ...(fin.data?.invoices ?? [])];
  return (
    <div className="space-y-3 text-sm" data-testid="deal-documents">
      <div className="flex gap-2">
        <Button onClick={() => setOpen({ kind: "quote" })}>ایجاد پیش‌فاکتور</Button>
        <Button variant="outline" onClick={() => setOpen({ kind: "invoice" })}>ایجاد فاکتور</Button>
      </div>
      {docs.length === 0 ? <p className="text-xs text-stone-500">هنوز سندی برای این معامله صادر نشده است.</p> : (
        <ul className="space-y-1">
          {docs.map((d: any) => (
            <li key={d.id} className="flex items-center gap-2 rounded-lg border p-2" data-testid="deal-doc">
              <span className="font-medium">{d.kind === "quote" ? "پیش‌فاکتور" : "فاکتور"} {faDigits(d.number)}{d.version > 1 ? ` (نسخه ${faDigits(d.version)})` : ""}</span>
              <Badge tone={QUOTE_TONE[d.status]}>{d.status_label}</Badge>
              <span className="text-xs text-stone-500">{d.total === null ? "" : money(d.total)}</span>
              <button className="mr-auto text-brand hover:underline" onClick={() => setOpen({ kind: d.kind, id: d.id })}>مشاهده</button>
              <Link href={`/finance/${d.kind === "quote" ? "quotes" : "invoices"}/${d.id}`} className="text-xs text-stone-400 hover:underline">صفحه‌ی کامل</Link>
            </li>
          ))}
        </ul>
      )}
      {open && (
        <WideModal title={open.kind === "quote" ? "پیش‌فاکتور" : "فاکتور"} onClose={() => { setOpen(null); onChanged(); }}>
          <DocWorkspace key={`${open.kind}-${open.id ?? "new"}`} kind={open.kind} id={open.id} itemId={it.id} onChanged={onChanged}
            onOpen={(k, id) => setOpen({ kind: k, id })} />
        </WideModal>
      )}
    </div>
  );
}
