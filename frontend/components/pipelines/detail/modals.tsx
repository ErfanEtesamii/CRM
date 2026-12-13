"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Button, Modal, Select } from "@/components/ui";
import LineItems, { toPayload } from "@/components/billing/line-items";
import WideModal from "@/components/billing/wide-modal";
import { usePipelines, type Kind } from "@/lib/pipelines";

export function LinesEditor({ it, onClose, onSaved, onError }: { it: any; onClose: () => void; onSaved: () => void; onError: (e: unknown) => void }) {
  const [rows, setRows] = useState<any[]>(it.lines.length ? it.lines : [{ title: "", qty: 1, unit_price: 0, discount_type: "amount", discount_value: 0, tax_percent: 0 }]);
  async function save(keep: boolean) {
    try {
      await api(`/items/${it.id}/lines?keep_manual_amount=${keep}`, { method: "PUT", json: toPayload(rows) });
      onSaved();
    } catch (e) { onError(e); }
  }
  return (
    <WideModal title="محصولات معامله" size="lg" onClose={onClose}>
      <LineItems rows={rows} onChange={setRows} itemId={it.id} />
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>انصراف</Button>
        {it.amount_manual && <Button variant="outline" onClick={() => save(true)}>ذخیره و نگه‌داشتن مبلغ دستی</Button>}
        <Button onClick={() => save(false)}>ذخیره (مبلغ = جمع محصولات)</Button>
      </div>
    </WideModal>
  );
}

export function MovePipeline({ kind, convert, current, onClose, onPick }: { kind: Kind; convert: boolean; current: string; onClose: () => void; onPick: (pid: string, sid?: string) => void }) {
  const pipes = usePipelines(kind);
  const [pid, setPid] = useState("");
  const [sid, setSid] = useState("");
  const p = pipes.data?.items.find((x) => x.id === pid);
  return (
    <Modal open onClose={onClose} title={convert ? "تبدیل به معامله" : "انتقال به کاریز دیگر"}>
      <div className="space-y-3 text-sm">
        <Select className="w-full" value={pid} onChange={(e) => { setPid(e.target.value); setSid(""); }} aria-label="کاریز">
          <option value="">کاریز را انتخاب کنید</option>
          {(pipes.data?.items ?? []).filter((x) => convert || x.id !== current).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
        </Select>
        {!convert && p && (
          <Select className="w-full" value={sid} onChange={(e) => setSid(e.target.value)} aria-label="مرحله">
            <option value="">مرحله اول</option>{p.stages.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
        )}
        {convert && <p className="text-hint">معامله در مرحله اول این کاریز با همان شخص، شرکت، مسئول و برچسب‌ها ساخته می‌شود و این کارت بسته می‌شود.</p>}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button disabled={!pid} onClick={() => onPick(pid, sid || undefined)}>{convert ? "تبدیل" : "انتقال"}</Button></div>
      </div>
    </Modal>
  );
}
