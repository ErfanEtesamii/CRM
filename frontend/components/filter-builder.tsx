"use client";
// Query builder («افزودن شرط»): conditions as Persian chips with and/or toggles and nested groups.
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CornerDownLeft, FolderPlus, Plus, SlidersHorizontal, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import { Input, Select, ListSkeleton, cn } from "@/components/ui";
import { jalaliToIso } from "@/lib/jalali";
import { toAsciiDigits } from "@/lib/fa";

type Leaf = { field: string; cmp: string; value?: any };
type Group = { op: "and" | "or"; items: (Leaf | Group)[] };
const NO_VALUE = new Set(["empty", "not_empty", "today", "yesterday", "this_week", "this_month"]);
const isGroup = (n: any): n is Group => n && "op" in n;
const DEPTH_TINT = ["", "bg-ov/40", "bg-ov/70"];

export default function FilterBuilder({ entity, value, onChange }: { entity: string; value: Group; onChange: (g: Group) => void }) {
  const reg = useQuery({ queryKey: ["filter-fields", entity], queryFn: () => api(`/filters/${entity}/fields`) });
  const [chips, setChips] = useState<string[]>([]);
  useEffect(() => {
    const leaves = JSON.stringify(value).includes('"field"');
    if (!leaves) return setChips([]);
    api(`/filters/${entity}/describe`, { method: "POST", json: { filter: value } }).then((r) => setChips(r.chips)).catch(() => {});
  }, [value, entity]);
  if (!reg.data) return <ListSkeleton rows={4} />;
  const empty = value.items.length === 0;
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-sm font-bold text-text"><SlidersHorizontal size={16} className="text-brand" /> فیلتر پیشرفته</div>
      {empty ? (
        <button onClick={() => onChange({ ...value, items: [{ field: reg.data.fields[0].key, cmp: reg.data.fields[0].comparators[0], value: "" }] })}
          className="flex w-full items-center justify-center gap-2 rounded-xl border-2 border-dashed border-line py-6 text-sm text-hint transition hover:border-brand hover:bg-brand-soft hover:text-brand">
          <Plus size={16} /> اولین شرط را اضافه کنید
        </button>
      ) : (
        <GroupEditor group={value} onChange={onChange} reg={reg.data} depth={0} />
      )}
      {chips.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 border-t border-line pt-2.5">
          <CornerDownLeft size={13} className="text-hint" />
          {chips.map((c, i) => <span key={i} className="rounded-full bg-brand-soft px-2.5 py-1 text-xs font-medium text-brand">{c}</span>)}
        </div>
      )}
    </div>
  );
}

function GroupEditor({ group, onChange, reg, depth }: { group: Group; onChange: (g: Group) => void; reg: any; depth: number }) {
  const set = (i: number, n: Leaf | Group | null) => {
    const items = [...group.items];
    if (n === null) items.splice(i, 1); else items[i] = n;
    onChange({ ...group, items });
  };
  const first = reg.fields[0];
  return (
    <div className={cn("space-y-2", depth > 0 && cn("rounded-xl border border-line p-2.5", DEPTH_TINT[Math.min(depth, 2)]))}>
      {group.items.map((n, i) => (
        <div key={i} className="flex items-start gap-2">
          {i > 0 && (
            <button onClick={() => onChange({ ...group, op: group.op === "and" ? "or" : "and" })}
              className="mt-0.5 shrink-0 rounded-full bg-card2 px-2.5 py-1 text-[11px] font-bold text-hint transition hover:bg-brand hover:text-brand-on"
              title="برای تغییر بین «و» / «یا» کلیک کنید">
              {group.op === "and" ? "و" : "یا"}
            </button>
          )}
          {i === 0 && <span className="mt-1.5 w-7 shrink-0 text-center text-[11px] text-hint">{depth > 0 ? "" : ""}</span>}
          <div className="min-w-0 flex-1">
            {isGroup(n) ? (
              <div className="flex items-start gap-1">
                <div className="min-w-0 flex-1"><GroupEditor group={n} onChange={(g) => set(i, g)} reg={reg} depth={depth + 1} /></div>
                <button aria-label="حذف گروه" onClick={() => set(i, null)} className="mt-1 shrink-0 rounded-md p-1 text-hint hover:bg-danger-soft hover:text-danger"><Trash2 size={14} /></button>
              </div>
            ) : (
              <LeafEditor leaf={n} reg={reg} onChange={(l) => set(i, l)} />
            )}
          </div>
        </div>
      ))}
      <div className="flex gap-2 ps-9">
        <button onClick={() => onChange({ ...group, items: [...group.items, { field: first.key, cmp: first.comparators[0], value: "" }] })}
          className="flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-brand hover:bg-brand-soft">
          <Plus size={13} /> شرط
        </button>
        <button onClick={() => onChange({ ...group, items: [...group.items, { op: "or", items: [] }] })}
          className="flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-hint hover:bg-ov">
          <FolderPlus size={13} /> گروه شرط
        </button>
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
    <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-line bg-card px-2 py-1.5 shadow-sm">
      <Select className="min-w-0 border-0 bg-transparent font-medium" value={leaf.field} onChange={(e) => {
        const nf = reg.fields.find((f: any) => f.key === e.target.value);
        onChange({ field: nf.key, cmp: nf.comparators[0], value: "" });
      }}>
        {Object.entries(groups).map(([g, fs]) => (
          <optgroup key={g} label={g}>{fs.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}</optgroup>
        ))}
      </Select>
      <span className="h-4 w-px bg-line" />
      <Select className="min-w-0 border-0 bg-transparent text-hint" value={leaf.cmp} onChange={(e) => onChange({ ...leaf, cmp: e.target.value })}>
        {fd.comparators.map((c: string) => <option key={c} value={c}>{reg.comparator_labels[c] ?? c}</option>)}
      </Select>
      {!NO_VALUE.has(leaf.cmp) && (<><span className="h-4 w-px bg-line" />
      {fd.type === "bool" ? (
        <Select className="border-0 bg-transparent" value={String(leaf.value)} onChange={(e) => onChange({ ...leaf, value: e.target.value === "true" })}>
          <option value="true">بله</option><option value="false">خیر</option>
        </Select>
      ) : fd.options ? (
        <Select className="border-0 bg-transparent" value={(leaf.value ?? [])[0] ?? ""} onChange={(e) => onChange({ ...leaf, value: [e.target.value] })}>
          <option value="">انتخاب کنید</option>
          {fd.options.map((o: any) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </Select>
      ) : (
        <Input className="w-40 border-0 bg-transparent px-1 focus:ring-0" placeholder={["date", "datetime"].includes(fd.type) ? "۱۴۰۵/۰۹/۰۱" : "مقدار"}
          defaultValue={leaf.value ?? ""} onBlur={(e) => setVal(e.target.value)} />
      )}</>)}
      <button aria-label="حذف شرط" onClick={() => onChange(null)} className="ms-auto rounded-md p-1 text-hint hover:bg-danger-soft hover:text-danger"><X size={14} /></button>
    </div>
  );
}
