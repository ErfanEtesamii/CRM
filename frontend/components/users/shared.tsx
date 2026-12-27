"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Button, Label, Modal, Select } from "@/components/ui";

/** Centre-crop to a 256px square JPEG in the browser, so large phone photos upload fine. */
export async function squarePhoto(file: File): Promise<Blob> {
  const img = await createImageBitmap(file);
  const side = Math.min(img.width, img.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 256;
  const g = canvas.getContext("2d")!;
  g.fillStyle = "#fff"; g.fillRect(0, 0, 256, 256);
  g.drawImage(img, (img.width - side) / 2, (img.height - side) / 2, side, side, 0, 0, 256, 256);
  return new Promise((ok, fail) => canvas.toBlob((b) => (b ? ok(b) : fail(new Error("canvas"))), "image/jpeg", 0.85));
}

export function DeactivateWizard({ user, users, onClose, onDone }: any) {
  const preview = useQuery({ queryKey: ["deact", user.id], queryFn: () => api(`/users/${user.id}/deactivation-preview`) });
  const [target, setTarget] = useState("");
  const [err, setErr] = useState("");
  const items = Object.entries(preview.data ?? {}) as [string, any][];
  const total = items.reduce((s, [, v]) => s + v.count, 0);
  async function go() {
    try {
      await api(`/users/${user.id}/deactivate`, { method: "POST", json: { target_user_id: target || null } });
      onDone(); onClose();
    } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  return (
    <Modal open onClose={onClose} title={`غیرفعال کردن ${user.full_name}`}>
      <div className="space-y-3 text-sm">
        {total === 0 ? <p>این کاربر هیچ مورد باز یا فعالیت برنامه‌ریزی‌شده‌ای ندارد.</p> : (
          <ul className="list-inside list-disc">{items.filter(([, v]) => v.count).map(([k, v]) => <li key={k}>{v.label}: {faDigits(v.count)}</li>)}</ul>
        )}
        {total > 0 && (<div><Label>همه موارد به این کاربر منتقل شود</Label>
          <Select value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">انتخاب کنید</option>
            {users.filter((u: any) => u.is_active && u.id !== user.id).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
          </Select></div>)}
        <p className="text-hint">با غیرفعال شدن، همه نشست‌های این کاربر بسته می‌شود.</p>
        {err && <p className="text-danger">{err}</p>}
        <div className="flex gap-2"><Button variant="danger" onClick={go} disabled={total > 0 && !target}>غیرفعال شود</Button><Button variant="ghost" onClick={onClose}>انصراف</Button></div>
      </div>
    </Modal>
  );
}

/** Removes departed colleagues from the lists; their history stays. Open items are kept unless a new owner is chosen. */
export function DeleteUsers({ list, users, onClose, onDone }: any) {
  const [target, setTarget] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const open = useQuery({
    queryKey: ["delete-preview", list.map((u: any) => u.id)],
    queryFn: async () => {
      const each = await Promise.all(list.map((u: any) => api(`/users/${u.id}/deactivation-preview`)));
      return each.map((p: any) => Object.values(p).reduce((s: number, v: any) => s + v.count, 0) as number);
    },
  });
  const counts: number[] = open.data ?? [];
  const total = counts.reduce((s, n) => s + n, 0);
  async function go() {
    setBusy(true); setErr("");
    try {
      for (const [i, u] of list.entries()) {
        if (target && counts[i]) await api(`/users/${u.id}/deactivate`, { method: "POST", json: { target_user_id: target } });
        await api(`/users/${u.id}`, { method: "DELETE" });
      }
      onDone(); onClose();
    } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); onDone(); setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title={list.length === 1 ? `حذف ${list[0].full_name}` : `حذف ${faDigits(list.length)} کاربر`}>
      <div className="space-y-3 text-sm">
        <p>از فهرست کاربران و انتخاب مسئول برداشته می‌شوند و دیگر نمی‌توانند وارد شوند. هیچ فعالیت و اطلاعاتی پاک نمی‌شود و نامشان روی کارهای قدیمی می‌ماند.</p>
        {list.length > 1 && <ul className="max-h-40 list-inside list-disc overflow-y-auto text-hint">{list.map((u: any, i: number) => <li key={u.id}>{u.full_name}{counts[i] ? ` (${faDigits(counts[i])} مورد باز)` : ""}</li>)}</ul>}
        {total > 0 && (<div><Label>{faDigits(total)} مورد باز یا برنامه‌ریزی‌شده دارند</Label>
          <Select aria-label="مورد‌های باز" value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">به نام خودشان بماند</option>
            {users.filter((u: any) => u.is_active && !list.some((x: any) => x.id === u.id)).map((u: any) => <option key={u.id} value={u.id}>منتقل شود به {u.full_name}</option>)}
          </Select></div>)}
        {err && <p className="text-danger">{err}</p>}
        <div className="flex gap-2"><Button variant="danger" onClick={go} disabled={busy || !open.isSuccess}>{busy ? "در حال حذف…" : "حذف شود"}</Button><Button variant="ghost" onClick={onClose}>انصراف</Button></div>
      </div>
    </Modal>
  );
}
