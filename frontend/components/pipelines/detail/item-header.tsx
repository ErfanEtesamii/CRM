"use client";
// Deal/case detail page header: title (inline-editable), status badge, pin, won/lost/close/reopen, AI menu and the ⋮ menu.
import { useState } from "react";
import { MoreVertical, Pencil, Pin } from "lucide-react";
import { faDigits } from "@/lib/fa";
import { AiPanel } from "@/components/ai/ai-panel";
import { Badge, Button, cn, Input } from "@/components/ui";
import { KIND, type Kind } from "@/lib/pipelines";

const TONE: Record<string, "brand" | "green" | "red" | "stone"> = { open: "brand", won: "green", lost: "red", closed: "stone" };

function MenuBtn({ children, onClick, danger }: { children: React.ReactNode; onClick: () => void; danger?: boolean }) {
  return <button className={cn("w-full rounded p-2 text-right", danger ? "text-danger hover:bg-danger-soft" : "hover:bg-ov")} onClick={onClick}>{children}</button>;
}

export default function ItemHeader({ it, id, kind, isOpen, onSaveTitle, onWon, onLost, onCloseCase, onReopen, onPin, onDuplicate, onMove, onConvert, onDelete }: {
  it: any; id: string; kind: Kind; isOpen: boolean;
  onSaveTitle: (title: string) => Promise<boolean> | boolean;
  onWon: () => void; onLost: () => void; onCloseCase: () => void; onReopen: () => void;
  onPin: () => void; onDuplicate: () => void; onMove: () => void; onConvert: () => void; onDelete: () => void;
}) {
  const [editTitle, setEditTitle] = useState(false);
  const [menu, setMenu] = useState(false);
  return (
    <div className="flex flex-wrap items-start gap-3">
      <div className="min-w-0 flex-1">
        {editTitle ? (
          <form className="flex gap-2" onSubmit={async (e) => { e.preventDefault(); const t = String(new FormData(e.currentTarget).get("t") ?? ""); if (await onSaveTitle(t)) setEditTitle(false); }}>
            <Input name="t" defaultValue={it.title} autoFocus aria-label="عنوان" />
            <Button type="submit">ذخیره</Button><Button type="button" variant="ghost" onClick={() => setEditTitle(false)}>انصراف</Button>
          </form>
        ) : (
          <h1 className="flex flex-wrap items-center gap-2 text-xl font-bold">
            {it.title} <span className="text-sm font-normal text-hint">#{faDigits(it.number)}</span>
            <Badge tone={TONE[it.status]}>{it.status_label}</Badge>
            {it.pinned && <Pin size={14} className="text-brand" aria-label="پین شده" />}
            {it.can.edit && <button aria-label="ویرایش عنوان" onClick={() => setEditTitle(true)}><Pencil size={14} className="text-hint" /></button>}
          </h1>
        )}
        <p className="text-sm text-hint">{KIND[kind].one} در کاریز «{it.pipeline.name}»{it.lost_reason ? ` — دلیل شکست: ${it.lost_reason}` : ""}</p>
      </div>
      <div className="flex items-center gap-2">
        {isOpen && kind === "deal" && <>
          <Button className="bg-success-solid hover:bg-success-solid" disabled={!it.can.won} onClick={onWon}>موفق شد</Button>
          <Button variant="danger" disabled={!it.can.lost} onClick={onLost}>ناموفق شد</Button>
        </>}
        {isOpen && kind === "case" && <Button variant="outline" onClick={onCloseCase}>بستن کارت</Button>}
        {!isOpen && <Button variant="outline" onClick={onReopen}>بازگشایی</Button>}
        <AiPanel itemId={id} />
        <div className="relative">
          <Button variant="ghost" aria-label="منو" onClick={() => setMenu((m) => !m)}><MoreVertical size={18} /></Button>
          {menu && (
            <div className="absolute left-0 z-20 w-48 rounded-lg border bg-card p-1 text-sm shadow " onMouseLeave={() => setMenu(false)}>
              <MenuBtn onClick={() => { onPin(); setMenu(false); }}>{it.pinned ? "برداشتن پین" : "پین"}</MenuBtn>
              <MenuBtn onClick={() => { setEditTitle(true); setMenu(false); }}>ویرایش</MenuBtn>
              <MenuBtn onClick={() => { setMenu(false); onDuplicate(); }}>{kind === "deal" ? "کپی معامله" : "کپی کارت"}</MenuBtn>
              {isOpen && <MenuBtn onClick={() => { setMenu(false); onMove(); }}>انتقال به کاریز دیگر</MenuBtn>}
              {isOpen && kind === "case" && <MenuBtn onClick={() => { setMenu(false); onConvert(); }}>تبدیل به معامله</MenuBtn>}
              <MenuBtn danger onClick={() => { setMenu(false); onDelete(); }}>حذف</MenuBtn>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
