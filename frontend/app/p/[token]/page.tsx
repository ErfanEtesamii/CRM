"use client";
// Public proforma page (SPEC 6.2.6): no login, tokenized URL, Farazhonar branding, lines, totals, validity,
// «تأیید و قبول پیش‌فاکتور» (name + mobile OTP) and «پرداخت آنلاین» when a gateway is connected.
import { ListSkeleton } from "@/components/ui";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";

async function call(path: string, init?: RequestInit & { json?: unknown }) {
  const r = await fetch(`/api/v1${path}`, { ...init, headers: init?.json !== undefined ? { "Content-Type": "application/json" } : undefined, body: init?.json !== undefined ? JSON.stringify(init.json) : undefined });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j?.detail?.message ?? "خطا در ارتباط با سرور");
  return j;
}

export default function PublicQuote() {
  const { token } = useParams<{ token: string }>();
  const [q, setQ] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [step, setStep] = useState<"view" | "otp" | "code" | "done">("view");
  const [name, setName] = useState("");
  const [mobile, setMobile] = useState("");
  const [code, setCode] = useState("");
  const [devCode, setDevCode] = useState<string | null>(null);
  const [done, setDone] = useState<{ invoice_number: string } | null>(null);
  const load = () => call(`/public/quotes/${token}`).then(setQ).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, [token]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (err && !q) return <main className="mx-auto max-w-xl p-8 text-center"><h1 className="text-lg font-bold">پیش‌فاکتور پیدا نشد</h1><p className="text-sm text-hint">لینک معتبر نیست یا هنوز ارسال نشده است.</p></main>;
  if (!q) return <main className="mx-auto max-w-md p-8"><ListSkeleton rows={4} /></main>;
  const accepted = q.status === "accepted" || done;
  return (
    <main className="mx-auto max-w-3xl space-y-4 p-4" data-testid="public-quote">
      <header className="flex items-center justify-between rounded-xl bg-card p-4 shadow-sm">
        <div><h1 className="text-xl font-bold">{q.seller.name || "فرازهنر"}</h1><p className="text-xs text-hint">{q.seller.address}{q.seller.phone ? ` · ${faDigits(q.seller.phone)}` : ""}</p></div>
        <div className="text-left text-sm"><p className="font-bold">پیش‌فاکتور {faDigits(q.number)}{q.version > 1 ? ` (نسخه ${faDigits(q.version)})` : ""}</p><p>تاریخ: {q.issue_date}</p>{q.valid_until && <p>اعتبار تا: {q.valid_until}</p>}</div>
      </header>
      <p className="text-sm">برای: <b>{q.buyer.name}</b></p>
      <div className="overflow-x-auto rounded-xl bg-card p-2 shadow-sm">
        <table className="w-full text-sm">
          <thead><tr className="border-b text-right text-xs text-hint"><th className="p-2">شرح</th><th>تعداد</th><th>قیمت واحد</th><th>تخفیف</th><th>جمع</th></tr></thead>
          <tbody>{q.lines.map((l: any, i: number) => (
            <tr key={i} className="border-b"><td className="p-2">{l.title}</td><td>{faDigits(l.qty)} {l.unit}</td><td>{money(l.unit_price)}</td><td>{l.discount_value ? (l.discount_type === "percent" ? `${faDigits(l.discount_value)}٪` : money(l.discount_value)) : "—"}</td><td>{money(l.total)}</td></tr>
          ))}</tbody>
        </table>
        <dl className="mr-auto mt-3 max-w-xs space-y-1 p-2 text-sm">
          <div className="flex justify-between"><dt>جمع اقلام</dt><dd>{money(q.subtotal)}</dd></div>
          <div className="flex justify-between"><dt>تخفیف</dt><dd>{money(q.discount_total)}</dd></div>
          <div className="flex justify-between"><dt>مالیات</dt><dd>{money(q.tax_total)}</dd></div>
          {q.shipping > 0 && <div className="flex justify-between"><dt>ارسال</dt><dd>{money(q.shipping)}</dd></div>}
          <div className="flex justify-between border-t pt-1 text-base font-bold"><dt>مبلغ قابل پرداخت</dt><dd data-testid="public-total">{money(q.total)}</dd></div>
        </dl>
      </div>
      {q.notes && <p className="whitespace-pre-wrap text-sm">{q.notes}</p>}
      {q.terms && <p className="whitespace-pre-wrap text-xs text-hint">{q.terms}</p>}
      {err && <p role="alert" className="rounded-lg bg-danger-soft p-2 text-sm text-danger">{err}</p>}
      {accepted ? (
        <p role="status" className="rounded-xl bg-success-soft p-4 text-center text-success" data-testid="accepted-banner">این پیش‌فاکتور تأیید شد{done ? ` و فاکتور شماره ${faDigits(done.invoice_number)} صادر شد` : ""}. سپاس از اعتماد شما.</p>
      ) : q.can_accept ? (
        <section className="space-y-2 rounded-xl bg-card p-4 shadow-sm">
          {step === "view" && <button className="w-full rounded-lg bg-accent py-3 font-bold text-on-accent" onClick={() => setStep("otp")}>تأیید و قبول پیش‌فاکتور</button>}
          {step === "otp" && (
            <form className="space-y-2" onSubmit={async (e) => { e.preventDefault(); setErr(null); try { const r = await call(`/public/quotes/${token}/otp`, { method: "POST", json: { name, mobile: toAsciiDigits(mobile) } }); setDevCode(r.dev_code ?? null); setStep("code"); } catch (x: any) { setErr(x.message); } }}>
              <input className="w-full rounded-lg border p-2" placeholder="نام و نام خانوادگی" aria-label="نام شما" value={name} onChange={(e) => setName(e.target.value)} />
              <input className="w-full rounded-lg border p-2" dir="ltr" placeholder="شماره موبایل" aria-label="شماره موبایل" value={mobile} onChange={(e) => setMobile(e.target.value)} />
              <button className="w-full rounded-lg bg-accent py-2 font-bold text-on-accent" type="submit">دریافت کد تأیید پیامکی</button>
            </form>
          )}
          {step === "code" && (
            <form className="space-y-2" onSubmit={async (e) => { e.preventDefault(); setErr(null); try { const r = await call(`/public/quotes/${token}/accept`, { method: "POST", json: { name, mobile: toAsciiDigits(mobile), code: toAsciiDigits(code) } }); setDone(r); setStep("done"); load(); } catch (x: any) { setErr(x.message); } }}>
              <p className="text-sm">کد ارسال‌شده به {faDigits(mobile)} را وارد کنید.</p>
              {devCode && <p className="text-xs text-hint" data-testid="dev-code">(محیط آزمایشی) کد: {devCode}</p>}
              <input className="w-full rounded-lg border p-2 text-center tracking-widest" dir="ltr" inputMode="numeric" aria-label="کد تأیید" value={code} onChange={(e) => setCode(e.target.value)} />
              <button className="w-full rounded-lg bg-accent py-2 font-bold text-on-accent" type="submit">تأیید نهایی</button>
            </form>
          )}
        </section>
      ) : <p className="text-center text-sm text-hint">وضعیت: {q.status_label}</p>}
      {accepted && q.gateway && (
        <button className="w-full rounded-lg border border-brand py-3 font-bold text-brand" onClick={async () => { try { const r = await call(`/public/quotes/${token}/pay`, { method: "POST" }); location.href = r.redirect; } catch (x: any) { setErr(x.message); } }}>پرداخت آنلاین</button>
      )}
      <p className="text-center"><a className="text-xs text-brand hover:underline" href={`/api/v1/public/quotes/${token}/pdf`}>دانلود PDF</a></p>
    </main>
  );
}
