"use client";
// Note hashtags (Didar settings «یادداشت‌ها»): active ones are suggested when writing a note; renaming rewrites old notes.
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Hash, Pencil, Plus, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Button, Card, ConfirmDialog, Empty, Input, ListSkeleton, Num, Switch, useToast } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

export default function Hashtags() {
  const qc = useQueryClient(); const toast = useToast();
  const q = useQuery<any[]>({ queryKey: ["hashtags"], queryFn: () => api("/hashtags") });
  const [name, setName] = useState("");
  const [edit, setEdit] = useState<{ id: string; name: string } | null>(null);
  const [del, setDel] = useState<any>(null);
  const inv = () => qc.invalidateQueries({ queryKey: ["hashtags"] });
  const add = useMutation({ mutationFn: () => api("/hashtags", { method: "POST", json: { name } }), onSuccess: () => { setName(""); toast.success("هشتگ ثبت شد"); inv(); }, onError: (e: any) => toast.error(e.message) });
  const save = useMutation({ mutationFn: (t: any) => api(`/hashtags/${t.id}`, { method: "PATCH", json: { name: t.name, active: t.active } }), onSuccess: () => { setEdit(null); inv(); qc.invalidateQueries({ queryKey: ["notes-center"] }); }, onError: (e: any) => toast.error(e.message) });
  const remove = useMutation({ mutationFn: (id: string) => api(`/hashtags/${id}`, { method: "DELETE" }), onSuccess: () => { setDel(null); toast.success("هشتگ حذف شد"); inv(); } });
  const rows = q.data ?? [];
  return (
    <div className="space-y-4">
      <PageHeader title="هشتگ یادداشت‌ها" description="هشتگ‌های فعال هنگام نوشتن یادداشت پیشنهاد می‌شوند؛ تغییر نام، یادداشت‌های قبلی را هم اصلاح می‌کند."
        actions={<Link href="/notes"><Button variant="outline">یادداشت‌ها</Button></Link>} />
      <Card>
        <form onSubmit={(e) => { e.preventDefault(); if (name.trim()) add.mutate(); }} className="mb-3 flex gap-2">
          <div className="relative flex-1"><Hash size={15} className="absolute start-3 top-1/2 -translate-y-1/2 text-hint" aria-hidden />
            <Input aria-label="هشتگ جدید" placeholder="مثلاً قسطی" value={name} onChange={(e) => setName(e.target.value)} style={{ paddingInlineStart: 34 }} /></div>
          <Button type="submit" loading={add.isPending}><Plus size={16} aria-hidden /> افزودن</Button>
        </form>
        {q.isLoading ? <ListSkeleton rows={4} /> : !rows.length ? <Empty icon={<Hash size={22} />} title="هنوز هشتگی ندارید" hint="مثلاً #قسطی، #نقدی، #چکی؛ هر هشتگی که در یادداشت بنویسید هم خودکار اینجا می‌آید." /> : (
          <div className="divide-y divide-line rounded-xl border border-line">
            {rows.map((t) => (
              <div key={t.id} className="flex items-center gap-3 px-3 py-2">
                {edit && edit.id === t.id ? (
                  <form className="flex flex-1 gap-1.5" onSubmit={(e) => { e.preventDefault(); save.mutate({ ...t, name: edit!.name }); }}>
                    <Input aria-label="نام" autoFocus value={edit.name} onChange={(e) => setEdit({ id: edit.id, name: e.target.value })} />
                    <Button size="sm" type="submit" aria-label="ذخیره"><Check size={14} /></Button><Button size="sm" variant="ghost" type="button" onClick={() => setEdit(null)} aria-label="انصراف"><X size={14} /></Button>
                  </form>
                ) : <>
                  <span className={t.active ? "font-bold text-brand" : "font-bold text-hint line-through"}>#{t.name}</span>
                  <span className="text-xs text-hint"><Num>{faDigits(t.uses)}</Num> یادداشت</span>
                  <span className="flex-1" />
                  <Switch checked={t.active} onChange={(v) => save.mutate({ ...t, active: v })} label="فعال" />
                  <button aria-label="تغییر نام" onClick={() => setEdit({ id: t.id, name: t.name })} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-ov"><Pencil size={14} /></button>
                  <button aria-label="حذف" onClick={() => setDel(t)} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-danger-soft hover:text-danger"><Trash2 size={14} /></button>
                </>}
              </div>
            ))}
          </div>
        )}
      </Card>
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} danger confirmLabel="حذف" busy={remove.isPending} title="حذف هشتگ؟"
        message={del ? `#${del.name} از فهرست حذف می‌شود؛ متن یادداشت‌های قبلی دست نمی‌خورد. برای پنهان کردن کافی است غیرفعالش کنید.` : ""} onConfirm={() => remove.mutate(del.id)} />
    </div>
  );
}
