"use client";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { toAsciiDigits } from "@/lib/fa";
import { Button, Card as Box, Input, Modal, Select } from "@/components/ui";
import { Field, Inline } from "./field";
import type { Kind } from "@/lib/pipelines";

export default function CustomFieldsCard({ kind, values, canCreate, onSave }: { kind: Kind; values: Record<string, any>; canCreate: boolean; onSave: (v: any) => void }) {
  const qc = useQueryClient();
  const defs = useQuery<any[]>({ queryKey: ["custom-fields", kind], queryFn: () => api(`/custom-fields/${kind}`) });
  const [create, setCreate] = useState(false);
  if (!defs.data?.length && !canCreate) return null;
  return (
    <Box className="space-y-2 text-sm">
      <p className="font-medium">فیلدهای اضافه</p>
      {(defs.data ?? []).map((d) => (
        <Field key={d.id} label={d.label}>
          {d.type === "bool" ? <input type="checkbox" checked={!!values[d.id]} onChange={(e) => onSave({ ...values, [d.id]: e.target.checked })} aria-label={d.label} />
            : d.type === "select" ? (
              <Select className="w-full" value={values[d.id] ?? ""} aria-label={d.label} onChange={(e) => onSave({ ...values, [d.id]: e.target.value || null })}>
                <option value="">—</option>{(d.options ?? []).map((o: any) => <option key={o.value ?? o} value={o.value ?? o}>{o.label ?? o}</option>)}
              </Select>
            ) : <Inline value={values[d.id] === undefined ? "—" : String(values[d.id])} raw={values[d.id] ?? ""} onSave={(v) => onSave({ ...values, [d.id]: v === "" ? null : d.type === "number" ? Number(toAsciiDigits(v)) : v })} />}
        </Field>
      ))}
      {canCreate && <button className="text-xs text-brand" onClick={() => setCreate(true)}>+ ایجاد فیلد جدید</button>}
      <Modal open={create} onClose={() => setCreate(false)} title="فیلد جدید">
        <form className="space-y-3" onSubmit={async (e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          await api(`/custom-fields/${kind}`, { method: "POST", json: { label: f.get("label"), type: f.get("type") } });
          qc.invalidateQueries({ queryKey: ["custom-fields", kind] });
          setCreate(false);
        }}>
          <Input name="label" required placeholder="عنوان فیلد" aria-label="عنوان فیلد" />
          <Select name="type" className="w-full" aria-label="نوع">
            <option value="text">متن</option><option value="number">عدد</option><option value="bool">بله/خیر</option>
          </Select>
          <div className="flex justify-end"><Button type="submit">ایجاد</Button></div>
        </form>
      </Modal>
    </Box>
  );
}
