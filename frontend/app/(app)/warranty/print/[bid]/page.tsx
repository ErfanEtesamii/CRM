"use client";
// Printable QR sheet: one label per serial (QR -> public activation page), 4 columns, cut lines. Use the browser's Print.
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import QRCode from "qrcode";
import { api } from "@/lib/api";

export default function PrintSheet() {
  const { bid } = useParams<{ bid: string }>();
  const [items, setItems] = useState<{ serial: string; img: string }[]>([]);
  useEffect(() => {
    api<any[]>(`/warranty/batches/${bid}/serials`).then(async (rows) => setItems(await Promise.all(rows.filter((r) => r.status === "new").map(async (r) => ({ serial: r.serial, img: await QRCode.toDataURL(r.url, { margin: 1, width: 160 }) })))));
  }, [bid]);
  return (
    <div className="p-4" dir="ltr"><button className="mb-3 rounded bg-accent px-3 py-1 text-on-accent print:hidden" onClick={() => window.print()}>چاپ</button>
      <div className="grid grid-cols-4 gap-2" data-testid="qr-sheet">{items.map((i) => <figure key={i.serial} className="break-inside-avoid border border-dashed p-2 text-center"><img src={i.img} alt={i.serial} className="mx-auto h-28 w-28" /><figcaption className="font-mono text-xs">{i.serial}</figcaption></figure>)}</div></div>);
}
