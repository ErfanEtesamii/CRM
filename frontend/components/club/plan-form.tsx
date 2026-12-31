"use client";
// A small form in a dialog: the plan page describes the fields and how to save them.
import { useState } from "react";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { Button, Field, Input, Modal, Textarea } from "@/components/ui";

export type FormField = { key: string; label: string; type: "lines" | "text" | "line" | "number"; value: string; hint?: string };
export type FormSpec = { title: string; fields: FormField[]; save: (values: Record<string, string>) => Promise<unknown> };

export function FormModal({ spec, onClose, onSaved }: { spec: FormSpec; onClose: () => void; onSaved: () => void }) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(spec.fields.map((f) => [f.key, f.value])));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save() {
    setError(""); setBusy(true);
    try { await spec.save(values); onSaved(); }
    catch (e) { setError(e instanceof Error ? e.message : "خطا در ذخیره"); }
    finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title={spec.title}>
      <div className="space-y-3">
        {spec.fields.map((f) => <Field key={f.key} label={f.label} note={f.hint}>{(a) => {
          const set = (v: string) => setValues((old) => ({ ...old, [f.key]: v }));
          if (f.type === "lines" || f.type === "text") return <Textarea {...a} rows={f.type === "lines" ? 8 : 3} value={values[f.key]} onChange={(e) => set(e.target.value)} />;
          if (f.type === "number") return <Input {...a} dir="ltr" inputMode="decimal" value={faDigits(values[f.key])} onChange={(e) => set(toAsciiDigits(e.target.value).replace(/[^\d.]/g, ""))} />;
          return <Input {...a} value={values[f.key]} onChange={(e) => set(e.target.value)} />;
        }}</Field>)}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button loading={busy} onClick={save}>ذخیره</Button></div>
      </div>
    </Modal>
  );
}
