"use client";
// Duplicates queue (SPEC 3.2 screen 5): merge or dismiss suggested pairs.
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Empty } from "@/components/ui";

export default function DuplicatesPage() {
  const qc = useQueryClient();
  const [entity, setEntity] = useState<"person" | "company">("person");
  const list = useQuery({ queryKey: ["merge-candidates", entity], queryFn: () => api(`/merge-candidates?entity=${entity}`) });
  const base = entity === "person" ? "/people" : "/companies";
  return (
    <div className="max-w-4xl space-y-4">
      <div className="flex items-center gap-3">
        <h1 className="text-xl font-bold">موارد تکراری</h1>
        <div className="flex rounded-lg border p-0.5 text-sm">
          {(["person", "company"] as const).map((e) => <button key={e} onClick={() => setEntity(e)} className={`rounded-md px-3 py-1 ${entity === e ? "bg-brand text-white" : ""}`}>{e === "person" ? "اشخاص" : "شرکت‌ها"}</button>)}
        </div>
      </div>
      <p className="text-sm text-stone-500">این فهرست هنگام ثبت و هر شب با شماره، ایمیل و نام مشابه در همان شهر ساخته می‌شود.</p>
      {(list.data ?? []).length === 0 ? <Empty title="مورد تکراری پیدا نشد" hint="همه چیز مرتب است." /> : (
        <Card className="p-0">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 text-stone-500 dark:bg-stone-800"><tr>{["رکورد اول", "رکورد دوم", "امتیاز", "دلیل", "تاریخ", ""].map((h) => <th key={h} className="p-3 text-right font-medium">{h}</th>)}</tr></thead>
            <tbody>
              {list.data.map((c: any) => (
                <tr key={c.id} className="border-t">
                  <td className="p-3"><Link className="text-brand" href={`${base}/${c.a.id}`}>{c.a.title}</Link></td>
                  <td className="p-3"><Link className="text-brand" href={`${base}/${c.b.id}`}>{c.b.title}</Link></td>
                  <td className="p-3"><Badge tone={c.score >= 90 ? "red" : "amber"}>{faDigits(c.score)}</Badge></td>
                  <td className="p-3">{c.reasons.join("، ")}</td>
                  <td className="p-3">{jDate(c.created_at)}</td>
                  <td className="flex gap-1 p-3">
                    <Link href={`/merge?entity=${entity}&a=${c.a.id}&b=${c.b.id}`}><Button variant="outline">ادغام</Button></Link>
                    <Button variant="ghost" onClick={async () => { await api(`/merge-candidates/${c.id}/dismiss`, { method: "POST" }); qc.invalidateQueries({ queryKey: ["merge-candidates"] }); }}>تکراری نیست</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
