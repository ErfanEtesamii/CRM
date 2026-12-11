"use client";
// Proforma / invoice editor (SPEC 6.2.3): lines pre-filled from the deal, buyer from person / company,
// RTL print preview (the same HTML that becomes the PDF), save draft, send link by SMS, PDF, new version,
// convert proforma -> invoice, discount approval, void.
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { Copy, Download, FilePlus2, Send } from "lucide-react";
import { api, ApiError, apiBlob, download } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { maxDiscountPercent } from "@/lib/money";
import { emptyLine, QUOTE_TONE, useBillingSettings, type Line } from "@/lib/billing";
import { todayIso, addDays } from "@/lib/activities";
import { Badge, Button, Input, Label } from "@/components/ui";
import { DateField } from "@/components/activities/activity-form";
import LineItems, { toPayload } from "./line-items";

type Kind = "quote" | "invoice";
const BASE = { quote: "quotes", invoice: "invoices" } as const;

export default function DocWorkspace({ kind, id, itemId, onChanged, onOpen }: { kind: Kind; id?: string; itemId?: string; onChanged?: () => void; onOpen?: (kind: Kind, id: string) => void }) {
  const qc = useQueryClient();
  const settings = useBillingSettings();
  const [doc, setDoc] = useState<any>(null);
  const [rows, setRows] = useState<Line[]>([emptyLine()]);
  const [shipping, setShipping] = useState(0);
  const [docDiscount, setDocDiscount] = useState(0);
  const [notes, setNotes] = useState("");
  const [terms, setTerms] = useState("");
  const [validUntil, setValidUntil] = useState(addDays(todayIso(), 7));
  const [plan, setPlan] = useState<{ on: boolean; count: number; first_due: string; interval_days: number; down_payment: number }>({ on: false, count: 3, first_due: addDays(todayIso(), 30), interval_days: 30, down_payment: 0 });
  const [html, setHtml] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const [link, setLink] = useState<string | null>(null);
  const editable = !doc || ["draft", "pending_approval"].includes(doc.status);

  const fail = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطای ناشناخته" });
  const hydrate = useCallback((d: any) => {
    setDoc(d);
    setRows(d.lines.map((l: any) => ({ ...l, qty: l.qty, unit_price: l.unit_price })));
    setShipping(d.shipping); setDocDiscount(d.doc_discount); setNotes(d.notes ?? ""); setTerms(d.terms ?? "");
    if (d.valid_until) setValidUntil(d.valid_until);
    if (d.payment_plan) setPlan({ on: true, ...d.payment_plan });
  }, []);
  const loadPreview = useCallback(async (d: any) => {
    if (!d || d.status === "pending_approval") { setHtml(null); return; }
    try { setHtml(await (await apiBlob(`/${BASE[kind]}/${d.id}/html`)).text()); } catch { setHtml(null); }
  }, [kind]);

  useEffect(() => {
    (async () => {
      try {
        if (id) { const d = await api(`/${BASE[kind]}/${id}`); hydrate(d); loadPreview(d); }
        else if (itemId) {
          const it = await api(`/items/${itemId}`);
          setRows(it.lines.length ? it.lines.map((l: any) => ({ product_id: l.product_id, title: l.title, qty: l.qty, unit_price: l.unit_price, discount_type: l.discount_type, discount_value: l.discount_value, tax_percent: l.tax_percent })) : [emptyLine(settings.data?.default_tax_percent ?? 0)]);
        }
      } catch (e) { fail(e); }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, itemId]);

  const over = maxDiscountPercent(toPayload(rows), docDiscount) > (settings.data?.discount_threshold ?? 100);
  const body = () => ({
    item_id: doc?.item_id ?? itemId ?? null, lines: toPayload(rows), shipping, doc_discount: docDiscount, notes: notes || null, terms: terms || null,
    ...(kind === "quote" ? { valid_until: validUntil, payment_plan: plan.on ? { count: plan.count, first_due: plan.first_due, interval_days: plan.interval_days, down_payment: plan.down_payment } : null } : {}),
  });
  async function save(): Promise<any | null> {
    setMsg(null);
    try {
      const d = doc ? await api(`/${BASE[kind]}/${doc.id}`, { method: "PATCH", json: body() }) : await api(`/${BASE[kind]}`, { method: "POST", json: body() });
      hydrate(d); await loadPreview(d); onChanged?.(); qc.invalidateQueries({ queryKey: ["item-finance"] });
      setMsg({ tone: "ok", text: d.status === "pending_approval" ? "ذخیره شد؛ تخفیف از حد مجاز بیشتر است و منتظر تأیید مدیر است" : "پیش‌نویس ذخیره شد" });
      if (!doc && onOpen) onOpen(kind, d.id);
      return d;
    } catch (e) { fail(e); return null; }
  }
  async function act(path: string, ok: string, json?: unknown, after?: (r: any) => void) {
    setMsg(null);
    try {
      const r = await api(`/${BASE[kind]}/${doc.id}/${path}`, { method: "POST", json });
      const d = await api(`/${BASE[kind]}/${doc.id}`); hydrate(d); await loadPreview(d);
      setMsg({ tone: "ok", text: ok }); onChanged?.(); qc.invalidateQueries({ queryKey: ["item-finance"] }); after?.(r);
    } catch (e) { fail(e); }
  }
  const tone = (s: string) => QUOTE_TONE[s] ?? "stone";

  return (
    <div className="grid gap-4 lg:grid-cols-2" data-testid="doc-workspace">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-base font-bold">{kind === "quote" ? "پیش‌فاکتور" : "فاکتور"} {doc ? faDigits(doc.number) : "جدید"}{doc?.version > 1 ? ` (نسخه ${faDigits(doc.version)})` : ""}</h3>
          {doc && <Badge tone={tone(doc.status)}>{doc.status_label}</Badge>}
          {doc?.item && <Link href={`/deals/${doc.item.id}`} className="text-xs text-brand hover:underline">معامله {faDigits(doc.item.number)}</Link>}
        </div>
        {doc && <p className="text-xs text-stone-500">خریدار: {doc.buyer?.name ?? "—"}{doc.buyer?.mobile ? ` · ${faDigits(doc.buyer.mobile)}` : ""}</p>}
        {over && editable && <p role="status" className="rounded-lg bg-amber-50 p-2 text-xs text-amber-800">تخفیف از حد مجاز ({faDigits(settings.data?.discount_threshold)}٪) بیشتر است؛ سند تا تأیید مدیر قابل ارسال و چاپ نیست.</p>}
        <LineItems rows={rows} onChange={setRows} itemId={doc?.item_id ?? itemId} shipping={shipping} docDiscount={docDiscount} onShipping={setShipping} onDocDiscount={setDocDiscount} readOnly={!editable} defaultTax={settings.data?.default_tax_percent ?? 0} />
        {kind === "quote" && (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Label>اعتبار تا</Label>
            {editable ? <DateField value={validUntil} onChange={setValidUntil} /> : <span>{doc?.valid_until}</span>}
          </div>
        )}
        <textarea value={notes} onChange={(e) => setNotes(e.target.value)} disabled={!editable} rows={2} placeholder="توضیحات" aria-label="توضیحات سند" className="w-full rounded-lg border p-2 text-sm" />
        <textarea value={terms} onChange={(e) => setTerms(e.target.value)} disabled={!editable} rows={2} placeholder="شرایط" aria-label="شرایط سند" className="w-full rounded-lg border p-2 text-sm" />
        {kind === "quote" && editable && (
          <div className="rounded-lg border p-3 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" checked={plan.on} onChange={(e) => setPlan({ ...plan, on: e.target.checked })} aria-label="برنامه اقساط همراه پیش‌فاکتور" /> برنامه‌ی اقساط (بعد از تأیید ساخته می‌شود)</label>
            {plan.on && (
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Label>تعداد</Label><Input className="w-16 py-1" value={plan.count} onChange={(e) => setPlan({ ...plan, count: Number(e.target.value) || 1 })} aria-label="تعداد اقساط" />
                <Label>اولین سررسید</Label><DateField value={plan.first_due} onChange={(v) => setPlan({ ...plan, first_due: v })} />
                <Label>فاصله (روز)</Label><Input className="w-16 py-1" value={plan.interval_days} onChange={(e) => setPlan({ ...plan, interval_days: Number(e.target.value) || 1 })} aria-label="فاصله اقساط" />
                <Label>پیش‌پرداخت</Label><Input className="w-32 py-1" value={plan.down_payment} onChange={(e) => setPlan({ ...plan, down_payment: Number(e.target.value.replace(/\D/g, "")) || 0 })} aria-label="پیش‌پرداخت" />
              </div>
            )}
          </div>
        )}
        {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={msg.tone === "err" ? "rounded-lg bg-red-50 p-2 text-sm text-red-700" : "rounded-lg bg-green-50 p-2 text-sm text-green-700"}>{msg.text}</p>}
        {link && (
          <p className="flex items-center gap-2 rounded-lg bg-stone-50 p-2 text-xs" dir="ltr">
            <span data-testid="public-link">{link}</span>
            <button aria-label="کپی لینک" onClick={() => navigator.clipboard?.writeText(link)}><Copy size={12} /></button>
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {editable && <Button onClick={save}>ذخیره پیش‌نویس</Button>}
          {doc && doc.status === "pending_approval" && <Button variant="outline" onClick={() => act("approve", "تخفیف تأیید شد")}>تأیید تخفیف (مدیر)</Button>}
          {doc && doc.status !== "pending_approval" && (
            <Button variant="outline" onClick={() => download(`/${BASE[kind]}/${doc.id}/pdf`, `${kind}-${doc.number}.pdf`).catch(fail)}><Download size={14} /> دانلود PDF</Button>
          )}
          {kind === "quote" && doc && ["draft", "sent", "viewed"].includes(doc.status) && (
            <Button variant="outline" onClick={async () => { const d = editable ? await save() : doc; if (d) act("send", "پیش‌فاکتور ارسال شد؛ لینک آماده است", { sms: true }, (r) => setLink(`${location.origin}${r.url}`)); }}><Send size={14} /> ارسال با پیامک / لینک</Button>
          )}
          {kind === "quote" && doc && ["draft", "sent", "viewed", "rejected", "expired"].includes(doc.status) && doc.version === Math.max(...doc.versions.map((v: any) => v.version)) && (
            <Button variant="outline" onClick={async () => { try { const n = await api(`/quotes/${doc.id}/new-version`, { method: "POST" }); hydrate(n); await loadPreview(n); onOpen?.("quote", n.id); setMsg({ tone: "ok", text: "نسخه جدید ساخته شد" }); } catch (e) { fail(e); } }}><FilePlus2 size={14} /> نسخه جدید</Button>
          )}
          {kind === "quote" && doc && ["draft", "sent", "viewed"].includes(doc.status) && (
            <Button onClick={() => act("accept", "به فاکتور تبدیل شد", undefined, (r) => onOpen?.("invoice", r.invoice_id))}>تبدیل به فاکتور</Button>
          )}
          {kind === "invoice" && doc?.status === "draft" && <Button onClick={() => act("issue", "فاکتور صادر شد")}>صدور فاکتور</Button>}
          {kind === "invoice" && doc && ["issued", "partially_paid", "draft"].includes(doc.status) && (
            <Button variant="danger" onClick={() => { const reason = window.prompt("دلیل باطل کردن فاکتور؟") ; if (reason !== null) act("void", "فاکتور باطل شد", { reason }); }}>باطل کردن</Button>
          )}
        </div>
        {kind === "quote" && doc?.versions?.length > 1 && (
          <p className="text-xs text-stone-500">نسخه‌ها: {doc.versions.map((v: any) => `${faDigits(v.version)} (${v.status === "superseded" ? "قدیمی" : "جاری"})`).join("، ")}</p>
        )}
      </div>
      <div className="min-h-[32rem] rounded-lg border bg-stone-100 p-2">
        <p className="mb-1 text-xs text-stone-500">پیش‌نمایش چاپ (A4، راست‌به‌چپ)</p>
        {html ? <iframe title="پیش‌نمایش چاپ" srcDoc={html} sandbox="" className="h-[36rem] w-full rounded bg-white" /> : (
          <p className="p-6 text-center text-sm text-stone-400">{doc?.status === "pending_approval" ? "تا تأیید تخفیف، پیش‌نمایش و چاپ ممکن نیست" : "پس از ذخیره‌ی پیش‌نویس، پیش‌نمایش اینجا نمایش داده می‌شود"}</p>
        )}
      </div>
    </div>
  );
}
