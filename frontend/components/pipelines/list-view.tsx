"use client";
// List view (SPEC 4.2.4): colored summary bar, query-builder chips, configurable columns, bulk actions, pages.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Columns3 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate, jDateTime } from "@/lib/jalali";
import { Badge, Button, Card as Box, cn, Empty, Modal, Num, Select, ListSkeleton } from "@/components/ui";
import { HealthIcons } from "@/components/pipelines/item-card";
import SendDialog from "@/components/sms/send-dialog";
import { cleanQuick, KIND, useLookup, usePipelines, useUsers, type Card, type Kind, type Quick } from "@/lib/pipelines";

const COLS: [string, string][] = [["status", "وضعیت"], ["title", "عنوان"], ["tags", "برچسب"], ["created_at", "تاریخ ثبت"],
  ["person", "شخص"], ["company", "شرکت"], ["owner", "مسئول"], ["pipeline", "کاریز"], ["stage", "مرحله"], ["amount", "مبلغ"],
  ["source", "شیوه آشنایی"], ["health", "سلامت"], ["next_activity_at", "فعالیت بعدی"], ["expected_close_date", "تاریخ احتمالی بستن"],
  ["number", "شماره"]];
const DEFAULT = ["status", "title", "tags", "created_at", "person", "owner", "stage", "amount", "health"];
const TONE: Record<string, "brand" | "green" | "red" | "stone"> = { open: "brand", won: "green", lost: "red", closed: "stone" };

export default function ListView({ kind, pipelineId, quick, q, filter, refreshKey, onToast }: {
  kind: Kind; pipelineId: string | null; quick: Quick; q: string; filter: any; refreshKey: number; onToast: (m: string) => void;
}) {
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<string[]>([]);
  const [sel, setSel] = useState<string[]>([]);
  const [cols, setCols] = useState<string[]>(DEFAULT);
  const [colsOpen, setColsOpen] = useState(false);
  const [bulk, setBulk] = useState("");
  const [smsOpen, setSmsOpen] = useState(false);
  const [bulkVal, setBulkVal] = useState("");
  const pipes = usePipelines(kind);
  const users = useUsers();
  const tags = useLookup("tags");
  useEffect(() => { try { const c = JSON.parse(localStorage.getItem(`crm.cols.${kind}`) || "null"); if (c) setCols(c); } catch { /* storage unavailable */ } }, [kind]);
  useEffect(() => { setPage(1); setSel([]); }, [quick, q, filter, pipelineId, status]);
  const body = { kind, pipeline_id: pipelineId, quick: cleanQuick(quick), q: q || null, filter, status, page, size: 25 };
  const list = useQuery({ queryKey: ["items", body, refreshKey], queryFn: () => api("/items/query", { method: "POST", json: body }) });
  const items: Card[] = list.data?.items ?? [];
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / 25));
  const s = list.data?.summary;
  const saveCols = (c: string[]) => { setCols(c); try { localStorage.setItem(`crm.cols.${kind}`, JSON.stringify(c)); } catch { /* ignore */ } };

  async function runBulk(action: string, value?: string) {
    try {
      const r = await api("/items/bulk", { method: "POST", json: { kind, ids: sel, action, value } });
      onToast(`${faDigits(r.done)} مورد انجام شد${r.skipped.length ? ` · ${faDigits(r.skipped.length)} مورد رد شد: ${r.skipped[0].reason}` : ""}`);
      setSel([]); setBulk(""); setBulkVal("");
      qc.invalidateQueries({ queryKey: ["items"] });
    } catch (e) { onToast((e as ApiError).message); }
  }
  async function exportNow() {
    try {
      const f = filter ?? null;
      await api("/exports", { method: "POST", json: { entity: kind, filter: f, columns: [] } });
      onToast("فایل خروجی ساخته شد؛ از «تنظیمات › خروجی» دانلود کنید");
    } catch (e) { onToast((e as ApiError).message); }
  }

  const statuses = kind === "deal" ? [["open", "جاری"], ["won", "موفق"], ["lost", "ناموفق"], ["total", "کل"]] : [["open", "باز"], ["closed", "بسته"], ["total", "کل"]];
  const allStages = (pipes.data?.items ?? []).flatMap((p) => p.stages.map((st) => ({ ...st, pipeline: p.name })));
  const cell = (it: Card, c: string) => {
    switch (c) {
      case "status": return <Badge tone={TONE[it.status]}>{it.status_label}</Badge>;
      case "title": return <Link className="font-medium text-brand hover:underline" href={`${KIND[kind].base}/${it.id}`}>{it.title}</Link>;
      case "tags": return <div className="flex flex-wrap gap-1">{it.tags.map((t) => <span key={t.id} className="rounded-full px-2 text-xs text-on-solid" style={{ background: t.color }}>{t.name}</span>)}</div>;
      case "created_at": return jDate(it.created_at);
      case "amount": return <span className="whitespace-nowrap">{it.amount === null ? "—" : money(it.amount)}</span>;
      case "health": return <HealthIcons h={it.health} />;
      case "next_activity_at": return it.next_activity_at ? jDateTime(it.next_activity_at) : "—";
      case "expected_close_date": return it.expected_close_date ? jDate(it.expected_close_date) : "—";
      case "number": return faDigits(it.number);
      case "stage": return `${it.stage_emoji ?? ""} ${it.stage}`;
      default: return (it as any)[c] ?? "—";
    }
  };
  return (
    <div className="space-y-3">
      {s && (
        <div className="grid grid-cols-2 gap-2 md:grid-cols-4" aria-label="خلاصه">
          {statuses.map(([k, l]) => {
            const active = k === "total" ? !status.length : status.includes(k);
            const numTone = k === "won" ? "text-success" : k === "lost" ? "text-danger" : k === "open" ? "text-brand" : "text-text";
            return (
              <button key={k} onClick={() => setStatus(k === "total" ? [] : [k])} aria-pressed={active}
                className={`rounded-xl border bg-card p-3 text-right ${active ? "ring-2 ring-accent border-accent" : "border-line"}`}>
                <p className="text-xs text-hint">{l}</p>
                <p className={`font-bold ${numTone}`}>{faDigits(s[k]?.count ?? 0)} مورد</p>
                {kind === "deal" && <p className="text-xs text-hint">{money(s[k]?.sum ?? 0)}</p>}
              </button>
            );
          })}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" onClick={() => setColsOpen(true)}><Columns3 size={16} /> ستون‌ها</Button>
        <Button variant="outline" onClick={exportNow}>خروجی اکسل</Button>
        {sel.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 rounded-lg bg-brand-soft px-3 py-1 text-sm" role="toolbar" aria-label="عملیات گروهی">
            <span>{faDigits(sel.length)} مورد انتخاب شده</span>
            <Select value={bulk} onChange={(e) => { setBulk(e.target.value); setBulkVal(""); }} aria-label="عملیات">
              <option value="">عملیات…</option>
              <option value="stage">تغییر مرحله</option><option value="owner">تغییر مسئول</option>
              <option value="tag_add">افزودن برچسب</option><option value="tag_remove">حذف برچسب</option>
              <option value="delete">حذف</option>
            </Select>
            <Button variant="outline" onClick={() => setSmsOpen(true)}>ارسال پیامک</Button>
            {bulk && bulk !== "delete" && (
              <Select value={bulkVal} onChange={(e) => setBulkVal(e.target.value)} aria-label="مقدار">
                <option value="">انتخاب…</option>
                {bulk === "stage" && allStages.map((st) => <option key={st.id} value={st.id}>{st.pipeline} › {st.name}</option>)}
                {bulk === "owner" && (users.data ?? []).filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
                {bulk.startsWith("tag") && (tags.data ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </Select>
            )}
            <Button disabled={!bulk || (bulk !== "delete" && !bulkVal)} onClick={() => {
              if (bulk === "delete" && !confirm(`${faDigits(sel.length)} مورد حذف شود؟`)) return;
              runBulk(bulk, bulkVal || undefined);
            }}>اجرا</Button>
          </div>
        )}
      </div>
      <Box className="overflow-x-auto p-0">
        {list.isLoading ? <ListSkeleton rows={6} /> : items.length === 0 ? <Empty title="موردی پیدا نشد" /> : (
          <table className="w-full text-sm">
            <thead className="bg-card text-hint "><tr>
              <th className="w-8 p-2"><input type="checkbox" aria-label="انتخاب همه" checked={sel.length > 0 && sel.length === items.filter((i) => i.id).length}
                onChange={(e) => setSel(e.target.checked ? items.filter((i) => i.id).map((i) => i.id) : [])} /></th>
              {cols.map((c) => (
                <th key={c} className={cn("p-2 text-right font-medium", c === "amount" && "min-w-[120px] whitespace-nowrap")}>
                  {COLS.find((x) => x[0] === c)?.[1]}
                  {c === "health" && <span title="فعالیت بعدی ندارد، عقب‌افتاده، راکد، فاسد شده" aria-label="راهنمای ستون سلامت" className="mr-1 cursor-help text-hint">ⓘ</span>}
                </th>
              ))}
            </tr></thead>
            <tbody>
              {items.map((it, i) => it.masked ? (
                <tr key={i} className="border-t text-hint"><td /><td className="p-2" colSpan={cols.length}>{it.title} (پنهان)</td></tr>
              ) : (
                <tr key={it.id} className="border-t hover:bg-ov ">
                  <td className="p-2"><input type="checkbox" aria-label={`انتخاب ${it.title}`} checked={sel.includes(it.id)} onChange={(e) => setSel(e.target.checked ? [...sel, it.id] : sel.filter((x) => x !== it.id))} /></td>
                  {cols.map((c) => <td key={c} className="p-2">{cell(it, c)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Box>
      <div className="flex items-center justify-center gap-2 text-sm">
        <Button variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>قبلی</Button>
        <span>صفحه <Num>{page}</Num> از <Num>{pages}</Num><span className="mx-1 text-hint">|</span><Num>{list.data?.total ?? 0}</Num> مورد</span>
        <Button variant="ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>بعدی</Button>
      </div>
      <Modal open={colsOpen} onClose={() => setColsOpen(false)} title="ستون‌ها">
        <div className="grid grid-cols-2 gap-2 text-sm">
          {COLS.filter(([k]) => kind === "deal" || !["amount", "expected_close_date"].includes(k)).map(([k, l]) => (
            <label key={k} className="flex items-center gap-2"><input type="checkbox" checked={cols.includes(k)}
              onChange={(e) => saveCols(e.target.checked ? [...cols, k] : cols.filter((x) => x !== k))} /> {l}</label>
          ))}
        </div>
        <div className="mt-4 flex justify-end"><Button onClick={() => setColsOpen(false)}>تأیید</Button></div>
      </Modal>
      <SendDialog open={smsOpen} onClose={() => setSmsOpen(false)}
        initialPeople={Array.from(new Map(items.filter((i) => sel.includes(i.id) && i.person_id)
          .map((i) => [i.person_id as string, { id: i.person_id as string, title: i.person as string }])).values())} />
    </div>
  );
}
