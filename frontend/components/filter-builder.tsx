"use client";
// Query builder («افزودن شرط»): conditions shown as Persian chips with and/or toggles and nested groups.
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Input, Select } from "@/components/ui";
import { jalaliToIso } from "@/lib/jalali";
import { toAsciiDigits } from "@/lib/fa";

type Leaf = { field: string; cmp: string; value?: any };
type Group = { op: "and" | "or"; items: (Leaf | Group)[] };
const NO_VALUE = new Set(["empty", "not_empty", "today", "yesterday", "this_week", "this_month"]);
const isGroup = (n: any): n is Group => n && "op" in n;

export default function FilterBuilder({ entity, value, onChange }: { entity: string; value: Group; onChange: (g: Group) => void }) {
  const reg = useQuery({ queryKey: ["filter-fields", entity], queryFn: () => api(`/filters/${entity}/fields`) });
  const [chips, setChips] = useState<string[]>([]);
  useEffect(() => {
    const leaves = JSON.stringify(value).includes('"field"');
    if (!leaves) return setChips([]);
    api(`/filters/${entity}/describe`, { method: "POST", json: { filter: value } }).then((r) => setChips(r.chips)).catch(() => {});
  }, [value, entity]);
  if (!reg.data) return <p className="text-sm text-stone-400">در حال بارگذاری…</p>;
  return (
    <div className="space-y-2">
      <GroupEditor group={value} onChange={onChange} reg={reg.data} root />
      {chips.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {chips.map((c, i) => <span key={i} className="rounded-full bg-brand-soft px-3 py-1 text-xs text-brand">{c}</span>)}
        </div>
      )}
    </div>
  );
}

function GroupEditor({ group, onChange, reg, root }: { group: Group; onChange: (g: Group) => void; reg: any; root?: boolean }) {
  const set = (i: number, n: Leaf | Group | null) => {
    const items = [...group.items];
    if (n === null) items.splice(i, 1); else items[i] = n;
    onChange({ ...group, items });
  };
  const first = reg.fields[0];
  return (
    <div className={root ? "space-y-2" : "space-y-2 rounded-lg border border-dashed p-2"}>
      {group.items.map((n, i) => (
        <div key={i}>
          {i > 0 && (
            <button className="my-1 rounded bg-stone-200 px-2 text-xs" onClick={() => onChange({ ...group, op: group.op === "and" ? "or" : "and" })}>
              {group.op === "and" ? "و" : "یا"}
            </button>
          )}
          {isGroup(n) ? (
            <div className="flex gap-1"><GroupEditor group={n} onChange={(g) => set(i, g)} reg={reg} />
              <button aria-label="حذف گروه" onClick={() => set(i, null)}><X size={14} /></button></div>
          ) : (
            <LeafEditor leaf={n} reg={reg} onChange={(l) => set(i, l)} />
          )}
        </div>
      ))}
      <div className="flex gap-2">
        <Button variant="outline" onClick={() => onChange({ ...group, items: [...group.items, { field: first.key, cmp: first.comparators[0], value: "" }] })}>
          <Plus size={14} /> افزودن شرط
        </Button>
        <Button variant="ghost" onClick={() => onChange({ ...group, items: [...group.items, { op: "or", items: [] }] })}>گروه شرط</Button>
      </div>
    </div>
  );
}

function LeafEditor({ leaf, reg, onChange }: { leaf: Leaf; reg: any; onChange: (l: Leaf | null) => void }) {
  const fd = reg.fields.find((f: any) => f.key === leaf.field) ?? reg.fields[0];
  const groups: Record<string, any[]> = {};
  reg.fields.forEach((f: any) => (groups[f.group || "سایر"] ??= []).push(f));
  const setVal = (raw: string) => {
    let v: any = toAsciiDigits(raw);
    if (["number", "money"].includes(fd.type)) v = v === "" ? "" : Number(v);
    if (["last_n_days", "next_n_days", "older_than_days"].includes(leaf.cmp)) v = Number(v);
    else if (["date", "datetime"].includes(fd.type) && /^1[34]\d\d[/-]\d{1,2}[/-]\d{1,2}$/.test(v)) v = jalaliToIso(v);
    onChange({ ...leaf, value: v });
  };
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select value={leaf.field} onChange={(e) => {
        const nf = reg.fields.find((f: any) => f.key === e.target.value);
        onChange({ field: nf.key, cmp: nf.comparators[0], value: "" });
      }}>
        {Object.entries(groups).map(([g, fs]) => (
          <optgroup key={g} label={g}>{fs.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}</optgroup>
        ))}
      </Select>
      <Select value={leaf.cmp} onChange={(e) => onChange({ ...leaf, cmp: e.target.value })}>
        {fd.comparators.map((c: string) => <option key={c} value={c}>{reg.comparator_labels[c] ?? c}</option>)}
      </Select>
      {!NO_VALUE.has(leaf.cmp) && (fd.type === "bool" ? (
        <Select value={String(leaf.value)} onChange={(e) => onChange({ ...leaf, value: e.target.value === "true" })}>
          <option value="true">بله</option><option value="false">خیر</option>
        </Select>
      ) : fd.options ? (
        <Select value={(leaf.value ?? [])[0] ?? ""} onChange={(e) => onChange({ ...leaf, value: [e.target.value] })}>
          <option value="">انتخاب کنید</option>
          {fd.options.map((o: any) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </Select>
      ) : (
        <Input className="w-48" placeholder={["date", "datetime"].includes(fd.type) ? "مثلاً ۱۴۰۵/۰۹/۰۱" : "مقدار"}
          defaultValue={leaf.value ?? ""} onBlur={(e) => setVal(e.target.value)} />
      ))}
      <button aria-label="حذف شرط" onClick={() => onChange(null)}><X size={14} /></button>
    </div>
  );
}
