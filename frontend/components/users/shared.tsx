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
