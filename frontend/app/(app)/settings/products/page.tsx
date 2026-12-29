"use client";
// Products (SPEC 6.2.1): group tree with counts, search across all products, table (title + description, code,
// unit, price, stock per warehouse, active toggle, group), add / edit product, add group, bulk price update by
// percent per group (preview first), per-warehouse stock edit. Bulk import lives in «ورود اطلاعات».
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { Boxes, ChevronLeft, ChevronRight, FileSpreadsheet, Layers, Package, Pencil, Percent, Plus } from "lucide-react";
import { Badge, Button, cn, Empty, Input, Label, SearchInput, Select, Switch } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import WideModal from "@/components/billing/wide-modal";

const WH: Record<string, string> = { tehran: "تهران", isfahan: "اصفهان", digikala_fbd: "FBD" };
// header and rows share one column template so the list stays aligned
const COLS = "grid items-center gap-3 grid-cols-[minmax(0,1fr)_auto_2.75rem_2rem] md:grid-cols-[minmax(0,1fr)_8rem_2.75rem_2rem] lg:grid-cols-[minmax(0,1fr)_6.5rem_8rem_7rem_6rem_2.75rem_2rem]";
const SIZE = 50;
const digits = (v: string) => Number(toAsciiDigits(v).replace(/[^\d.]/g, "")) || 0;

export default function ProductsPage() {
  const qc = useQueryClient();
  const [gid, setGid] = useState<string>("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [edit, setEdit] = useState<any | "new" | null>(null);
  const [bulk, setBulk] = useState(false);
  const [groupName, setGroupName] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const groups = useQuery({ queryKey: ["product-groups"], queryFn: () => api<any>("/product-groups") });
  const list = useQuery({ placeholderData: (prev: any) => prev, queryKey: ["products", gid, q, page], queryFn: () => api<any>(`/products?size=${SIZE}&page=${page}${gid ? `&group_id=${gid}` : ""}${q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ""}`) });
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / SIZE));
  // deleting the last product of the last page must not leave an empty screen
  useEffect(() => { if (list.data && page > pages) setPage(pages); }, [list.data, page, pages]);
  const go = (n: number) => { setPage(n); window.scrollTo({ top: 0 }); };
  const refresh = () => { qc.invalidateQueries({ queryKey: ["products"] }); qc.invalidateQueries({ queryKey: ["product-groups"] }); };
  const wrap = async (fn: () => Promise<unknown>) => { setErr(null); try { await fn(); refresh(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); } };
  return (
    <div className="space-y-4">
      <PageHeader title="محصولات" description="کاتالوگ کالاها و خدمات، قیمت و موجودی انبارها؛ فاکتورها و معاملات از همین‌جا محصول انتخاب می‌کنند."
        actions={<>
          <Link href="/settings/import" className="inline-flex min-h-9 items-center gap-2 rounded-md px-3 text-sm text-brand hover:bg-ov"><FileSpreadsheet size={16} aria-hidden /> ورود از اکسل</Link>
          <Button variant="outline" onClick={() => setBulk(true)}><Percent size={16} aria-hidden /> تغییر قیمت گروهی</Button>
          <Button onClick={() => setEdit("new")}><Plus size={16} aria-hidden /> افزودن محصول</Button></>} />
      <SearchInput className="max-w-xl" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} onClear={() => { setQ(""); setPage(1); }} placeholder="جستجو در همه محصولات (کد، عنوان، کد بازار)…" aria-label="جستجوی محصول" />
      {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      <div className="grid gap-4 md:grid-cols-[14rem_minmax(0,1fr)]">
        <aside className="flex h-fit max-h-[60vh] flex-col gap-1 rounded-2xl border border-line bg-card p-3 text-sm shadow-sm md:sticky md:top-20 md:max-h-[calc(100vh-13rem)]" aria-label="گروه‌ها">
          <div className="mb-2 flex items-center gap-2 px-1 text-xs font-extrabold text-hint"><Layers size={14} aria-hidden /> گروه‌های محصول</div>
          <div className="min-h-0 flex-1 space-y-1 overflow-y-auto overscroll-contain [scrollbar-width:thin]">
          <button onClick={() => { setGid(""); setPage(1); }} className={cn("flex w-full items-center justify-between rounded-xl px-3 py-2 font-medium transition", !gid ? "bg-brand-soft font-extrabold text-brand" : "hover:bg-ov")}>همه محصولات <Badge tone={!gid ? "brand" : "neutral"}>{faDigits(groups.data?.total ?? 0)}</Badge></button>
          {(groups.data?.groups ?? []).map((g: any) => (
            <button key={g.id} onClick={() => { setGid(g.id); setPage(1); }} data-testid="group-item" className={cn("flex w-full items-center justify-between rounded-xl px-3 py-2 text-right font-medium transition", gid === g.id ? "bg-brand-soft font-extrabold text-brand" : "hover:bg-ov")}>{g.name}<Badge tone={gid === g.id ? "brand" : "neutral"}>{faDigits(g.count)}</Badge></button>
          ))}
          </div>
          <form className="flex gap-1 border-t border-line pt-3" onSubmit={(e) => { e.preventDefault(); if (groupName.trim()) wrap(async () => { await api("/product-groups", { method: "POST", json: { name: groupName } }); setGroupName(""); }); }}>
            <Input className="py-1" value={groupName} onChange={(e) => setGroupName(e.target.value)} placeholder="گروه جدید" aria-label="نام گروه جدید" /><Button type="submit" variant="outline" className="px-2">+</Button>
          </form>
        </aside>
        <div>
          {list.data && list.data.items.length === 0 ? <div className="rounded-2xl border border-dashed border-line"><Empty icon={<Boxes size={22} />} title="محصولی پیدا نشد" hint="جستجو یا گروه را عوض کنید، یا یک محصول تازه بسازید." /></div> : (
            <div className="space-y-1" data-testid="products-table">
              <div aria-hidden className={cn(COLS, "px-3 text-[11px] font-bold text-hint max-md:hidden")}>
                <span>عنوان</span><span className="max-lg:hidden">کد</span><span>قیمت</span><span className="max-lg:hidden">تهران / اصفهان</span><span className="max-lg:hidden">گروه</span><span>فعال</span><span />
              </div>
              <ul className="space-y-1">
                {list.data?.items.map((p: any) => {
                  const reserved = Object.values(p.stock ?? {}).reduce((a: number, s: any) => a + (s.reserved || 0), 0) as number;
                  return (
                    <li key={p.id} data-testid="product-row" className={cn(COLS, "min-h-11 rounded-lg border border-line bg-gradient-to-l from-[var(--brand-soft)] to-[var(--card)] to-60% px-3 py-1 text-[13px] transition hover:border-[var(--brand)] hover:shadow-md", !p.active && "opacity-60")}>
                      <div className="flex min-w-0 items-center gap-2.5">
                        <span aria-hidden className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-card text-brand max-sm:hidden"><Package size={14} /></span>
                        <div className="min-w-0 leading-5">
                          <div title={p.title} className="truncate font-bold">{p.title}</div>
                          {p.description && <div title={p.description} className="truncate text-[11px] text-hint">{p.description}</div>}
                        </div>
                      </div>
                      <span dir="ltr" title={p.code} className="truncate text-right font-mono text-[11px] text-hint max-lg:hidden">{p.code}</span>
                      <span className="whitespace-nowrap font-extrabold">{money(p.price)}</span>
                      <span className="whitespace-nowrap text-hint max-lg:hidden">{faDigits(p.stock?.tehran?.on_hand ?? 0)} / {faDigits(p.stock?.isfahan?.on_hand ?? 0)} {p.unit}{reserved > 0 && <span title="رزرو" className="mr-1 text-[11px] text-warning">(رزرو {faDigits(reserved)})</span>}</span>
                      <span className="min-w-0 truncate max-lg:hidden">{p.group ? <Badge tone="brand">{p.group}</Badge> : "—"}</span>
                      <Switch label={`فعال بودن ${p.title}`} checked={p.active} onChange={(v) => wrap(() => api(`/products/${p.id}`, { method: "PATCH", json: { active: v } }))} />
                      <button type="button" aria-label={`ویرایش ${p.title}`} title="ویرایش" onClick={() => setEdit(p)} className="inline-flex h-8 w-8 items-center justify-center rounded-md text-hint transition hover:bg-card hover:text-brand"><Pencil size={15} aria-hidden /></button>
                    </li>
                  );
                })}
              </ul>
              {pages > 1 && (
                <nav aria-label="صفحه‌بندی محصولات" className="flex flex-wrap items-center justify-center gap-3 pt-2 text-sm">
                  <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => go(page - 1)}><ChevronRight size={15} aria-hidden />قبلی</Button>
                  <span className="text-hint">صفحه {faDigits(page)} از {faDigits(pages)}، {faDigits(list.data?.total ?? 0)} محصول</span>
                  <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => go(page + 1)}>بعدی<ChevronLeft size={15} aria-hidden /></Button>
                </nav>
              )}
            </div>
          )}
        </div>
      </div>
      {edit && <ProductDialog p={edit === "new" ? null : edit} groups={groups.data?.groups ?? []} defaultGroup={gid} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); refresh(); }} />}
      {bulk && <BulkPrice groups={groups.data?.groups ?? []} defaultGroup={gid} onClose={() => setBulk(false)} onDone={() => { setBulk(false); refresh(); }} />}
    </div>
  );
}

function ProductDialog({ p, groups, defaultGroup, onClose, onSaved }: { p: any | null; groups: any[]; defaultGroup: string; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState<any>(p ?? { code: "", title: "", description: "", group_id: defaultGroup || "", unit: "عدد", price: 0, cost_price: 0, tax_percent: 0 });
  const [stock, setStock] = useState<Record<string, string>>({ tehran: String(p?.stock?.tehran?.on_hand ?? 0), isfahan: String(p?.stock?.isfahan?.on_hand ?? 0), digikala_fbd: String(p?.stock?.digikala_fbd?.on_hand ?? 0) });
  const [err, setErr] = useState<string | null>(null);
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  async function save() {
    setErr(null);
    try {
      const body = { code: f.code, title: f.title, description: f.description || null, group_id: f.group_id || null, unit: f.unit, price: digits(String(f.price)), cost_price: digits(String(f.cost_price ?? 0)), tax_percent: digits(String(f.tax_percent)) };
      const saved = p ? await api(`/products/${p.id}`, { method: "PATCH", json: body }) : await api("/products", { method: "POST", json: body });
      for (const [wh, v] of Object.entries(stock)) {
        const cur = p?.stock?.[wh]?.on_hand ?? 0;
        if (digits(v) !== cur) await api(`/products/${saved.id}/stock`, { method: "PUT", json: { warehouse: wh, new_on_hand: digits(v) } });
      }
      onSaved();
    } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  return (
    <WideModal title={p ? "ویرایش محصول" : "افزودن محصول"} size="lg" onClose={onClose}>
      <div className="grid grid-cols-2 gap-3 text-sm">
        <div><Label>کد</Label><Input value={f.code} onChange={(e) => set("code", e.target.value)} aria-label="کد محصول" /></div>
        <div><Label>عنوان</Label><Input value={f.title} onChange={(e) => set("title", e.target.value)} aria-label="عنوان محصول" /></div>
        <div className="col-span-2"><Label>توضیح</Label><Input value={f.description ?? ""} onChange={(e) => set("description", e.target.value)} aria-label="توضیح محصول" /></div>
        <div><Label>گروه</Label><Select className="w-full" value={f.group_id ?? ""} onChange={(e) => set("group_id", e.target.value)} aria-label="گروه محصول"><option value="">—</option>{groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}</Select></div>
        <div><Label>واحد</Label><Input value={f.unit} onChange={(e) => set("unit", e.target.value)} aria-label="واحد" /></div>
        <div><Label>قیمت فروش (ریال)</Label><Input value={f.price} onChange={(e) => set("price", e.target.value)} aria-label="قیمت فروش" /></div>
        <div><Label>قیمت تمام‌شده (ریال)</Label><Input value={f.cost_price ?? 0} onChange={(e) => set("cost_price", e.target.value)} aria-label="قیمت تمام‌شده" /></div>
        <div><Label>مالیات ٪</Label><Input value={f.tax_percent} onChange={(e) => set("tax_percent", e.target.value)} aria-label="مالیات محصول" /></div>
        <div className="col-span-2 grid grid-cols-3 gap-2">{Object.entries(WH).map(([k, l]) => <div key={k}><Label>موجودی {l}</Label><Input value={stock[k]} onChange={(e) => setStock({ ...stock, [k]: e.target.value })} aria-label={`موجودی ${l}`} /></div>)}</div>
      </div>
      {err && <p role="alert" className="mt-2 text-sm text-danger">{err}</p>}
      <div className="mt-4 flex justify-between">
        {p ? <Button variant="danger" onClick={async () => { try { const r = await api(`/products/${p.id}`, { method: "DELETE" }); if (r.result === "deactivated") alert("این محصول در معامله یا سند استفاده شده بود؛ فقط غیرفعال شد."); onSaved(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); } }}>حذف</Button> : <span />}
        <div className="flex gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button onClick={save}>ذخیره</Button></div>
      </div>
    </WideModal>
  );
}

function BulkPrice({ groups, defaultGroup, onClose, onDone }: { groups: any[]; defaultGroup: string; onClose: () => void; onDone: () => void }) {
  const [gid, setGid] = useState(defaultGroup);
  const [pct, setPct] = useState("10");
  const [prev, setPrev] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const call = (apply: boolean) => api("/products/bulk-price", { method: "POST", json: { group_id: gid || null, percent: Number(toAsciiDigits(pct).replace("٫", ".")) || 0, apply } });
  return (
    <WideModal title="تغییر قیمت گروهی" size="lg" onClose={onClose}>
      <div className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <Select value={gid} onChange={(e) => { setGid(e.target.value); setPrev(null); }} aria-label="گروه"><option value="">همه گروه‌ها</option>{groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}</Select>
          <Label>درصد تغییر (منفی = کاهش)</Label><Input className="w-24" value={pct} onChange={(e) => { setPct(e.target.value); setPrev(null); }} aria-label="درصد تغییر قیمت" />
          <Button variant="outline" onClick={async () => { setErr(null); try { setPrev(await call(false)); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); } }}>پیش‌نمایش</Button>
        </div>
        <p className="text-xs text-hint">قیمت اسناد و معاملاتی که قبلاً ساخته شده تغییر نمی‌کند.</p>
        {prev && (
          <>
            <p data-testid="bulk-preview">{faDigits(prev.count)} محصول تغییر می‌کند. نمونه: {prev.changes.slice(0, 3).map((c: any) => `${c.title}: ${money(c.old)} ← ${money(c.new)}`).join(" | ")}</p>
            <Button onClick={async () => { try { await call(true); onDone(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); } }}>اعمال تغییر روی {faDigits(prev.count)} محصول</Button>
          </>
        )}
        {err && <p role="alert" className="text-danger">{err}</p>}
      </div>
    </WideModal>
  );
}
