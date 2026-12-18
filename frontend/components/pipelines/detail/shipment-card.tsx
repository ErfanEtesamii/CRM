"use client";
// Shipment of a deal: carrier, tracking code, express number, shipped / delivered, and the printable label.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Printer, Truck } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card as Box, Input, Label, useToast } from "@/components/ui";

export default function ShipmentCard({ itemId, canEdit }: { itemId: string; canEdit: boolean }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery<any>({ queryKey: ["shipment", itemId], queryFn: () => api(`/items/${itemId}/shipment`) });
  const [f, setF] = useState({ carrier: "", tracking_code: "", ship_from_city: "", express: false });
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const s = q.data;
    if (s) setF({ carrier: s.carrier ?? "", tracking_code: s.tracking_code ?? "", ship_from_city: s.ship_from_city ?? "", express: !!s.express });
  }, [q.data]);
  if (q.isLoading) return null;
  const s = q.data;
  async function save(status?: string) {
    setBusy(true);
    try {
      await api(`/items/${itemId}/shipment`, { method: "PUT", json: { ...f, carrier: f.carrier || null, tracking_code: f.tracking_code || null, ship_from_city: f.ship_from_city || null, status: status ?? null } });
      qc.invalidateQueries({ queryKey: ["shipment", itemId] });
      toast.success(status === "shipped" ? "ارسال ثبت شد" : status === "delivered" ? "تحویل ثبت شد" : "ذخیره شد");
    } catch (e) { toast.error((e as ApiError).message); } finally { setBusy(false); }
  }
  const state = s?.delivered_at ? <Badge tone="success">تحویل شد</Badge> : s?.shipped_at ? <Badge tone="info">ارسال شد</Badge> : <Badge>آماده‌سازی</Badge>;
  return (
    <Box title={<span className="flex items-center gap-1.5"><Truck size={16} aria-hidden /> ارسال</span>}
      action={<span className="flex items-center gap-2">{s?.express && s.daily_seq && <Badge tone="warning">فوری {faDigits(s.daily_seq)}</Badge>}{state}</span>}>
      <div className="grid grid-cols-2 gap-2 text-sm">
        <div><Label>شرکت حمل</Label><Input disabled={!canEdit} placeholder="پست پیشتاز" value={f.carrier} onChange={(e) => setF({ ...f, carrier: e.target.value })} /></div>
        <div><Label>کد رهگیری</Label><Input disabled={!canEdit} dir="ltr" value={f.tracking_code} onChange={(e) => setF({ ...f, tracking_code: e.target.value })} /></div>
        <div><Label>شهر مبدأ</Label><Input disabled={!canEdit} value={f.ship_from_city} onChange={(e) => setF({ ...f, ship_from_city: e.target.value })} /></div>
        <label className="flex items-end gap-2 pb-2 text-sm"><input type="checkbox" disabled={!canEdit} checked={f.express} onChange={(e) => setF({ ...f, express: e.target.checked })} /> ارسال فوری</label>
      </div>
      {(s?.shipped_at || s?.delivered_at || s?.label_printed_at) && (
        <p className="mt-2 text-xs text-hint">
          {s.label_printed_at && <>برچسب: {jDateTime(s.label_printed_at)} </>}
          {s.shipped_at && <>| ارسال: {jDateTime(s.shipped_at)} </>}
          {s.delivered_at && <>| تحویل: {jDateTime(s.delivered_at)}</>}
        </p>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {canEdit && <Button disabled={busy} onClick={() => save()}>ذخیره</Button>}
        {canEdit && !s?.shipped_at && <Button variant="outline" disabled={busy} onClick={() => save("shipped")}>ارسال شد</Button>}
        {canEdit && s?.shipped_at && !s?.delivered_at && <Button variant="outline" disabled={busy} onClick={() => save("delivered")}>تحویل شد</Button>}
        <Link href={`/deals/${itemId}/label`} target="_blank" className="inline-flex min-h-9 items-center gap-1 rounded-md px-3 text-sm text-brand hover:bg-ov"><Printer size={16} aria-hidden /> چاپ برچسب</Link>
      </div>
    </Box>
  );
}
