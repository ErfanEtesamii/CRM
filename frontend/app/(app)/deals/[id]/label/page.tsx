"use client";
// Printable shipping label (10 x 15 cm): sender, recipient, address, phone, items, tracking code with QR, express number.
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import QRCode from "qrcode";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Button, ListSkeleton } from "@/components/ui";

export default function ShippingLabel() {
  const { id } = useParams<{ id: string }>();
  const [d, setD] = useState<any>(null);
  const [qr, setQr] = useState("");
  useEffect(() => {
    api(`/items/${id}/label`).then(async (r) => {
      setD(r);
      const code = r.shipment?.tracking_code || `#${r.number}`;
      setQr(await QRCode.toDataURL(code, { margin: 1, width: 180 }));
    });
  }, [id]);
  if (!d) return <ListSkeleton rows={4} />;
  const a = d.recipient.address;
  const sh = d.shipment;
  return (
    <div className="mx-auto max-w-md space-y-3 p-4">
      <style>{`@media print { @page { size: 100mm 150mm; margin: 4mm } body * { visibility: hidden } #label, #label * { visibility: visible } #label { position: absolute; inset: 0 } }`}</style>
      <div className="flex justify-between print:hidden"><p className="text-sm text-hint">برچسب ارسال معامله <bdi>#{faDigits(d.number)}</bdi></p><Button onClick={() => window.print()}>چاپ</Button></div>
      <div id="label" data-testid="shipping-label" className="space-y-3 rounded-lg border-2 border-text bg-card p-4 text-text">
        <div className="flex items-start justify-between gap-3 border-b border-dashed border-line pb-2">
          <div><p className="text-xs text-hint">فرستنده</p><p className="font-bold">{d.sender}</p>{sh?.ship_from_city && <p className="text-xs">{sh.ship_from_city}</p>}</div>
          {sh?.express && sh.daily_seq && <div className="rounded-md border-2 border-text px-3 py-1 text-center"><p className="text-[10px]">فوری</p><p className="text-2xl font-extrabold">{faDigits(sh.daily_seq)}</p></div>}
        </div>
        <div>
          <p className="text-xs text-hint">گیرنده</p>
          <p className="text-lg font-extrabold">{d.recipient.name ?? "—"}</p>
          {d.recipient.phone && <p className="font-bold" dir="ltr" style={{ textAlign: "right" }}>{faDigits(d.recipient.phone)}</p>}
          {a ? <p className="mt-1 text-sm leading-6">{[a.province, a.city, a.line].filter(Boolean).join("، ")}{a.postal_code && <> | کد پستی: <bdi>{faDigits(a.postal_code)}</bdi></>}</p>
            : <p className="mt-1 text-sm text-hint">نشانی ثبت نشده است.</p>}
        </div>
        {d.items.length > 0 && <ul className="border-t border-dashed border-line pt-2 text-xs">{d.items.map((x: any, i: number) => <li key={i} className="flex justify-between"><span>{x.title}</span><span>{faDigits(x.qty)} عدد</span></li>)}</ul>}
        <div className="flex items-center justify-between gap-3 border-t border-dashed border-line pt-2">
          <div className="text-xs">
            <p>سفارش <bdi>#{faDigits(d.number)}</bdi>{d.external_ref && <> | <bdi dir="ltr">{d.external_ref}</bdi></>}</p>
            {sh?.carrier && <p>حمل: {sh.carrier}</p>}
            {sh?.tracking_code && <p className="font-mono text-sm font-bold" dir="ltr">{sh.tracking_code}</p>}
            <p className="text-hint">{jDate(new Date())}</p>
          </div>
          {qr && <img src={qr} alt="کد رهگیری" className="h-24 w-24" />}
        </div>
      </div>
    </div>
  );
}
