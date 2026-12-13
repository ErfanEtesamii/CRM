"use client";
// Duplicates queue (SPEC 3.2 screen 5): merge or dismiss suggested pairs.
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Building2, UserRound } from "lucide-react";
import { Badge, Button, Card, Empty } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { SegTabs } from "@/components/ui/seg-tabs";

export default function DuplicatesPage() {
  const qc = useQueryClient();
  const [entity, setEntity] = useState<"person" | "company">("person");
  const list = useQuery({ queryKey: ["merge-candidates", entity], queryFn: () => api(`/merge-candidates?entity=${entity}`) });
  const base = entity === "person" ? "/people" : "/companies";
  return (
    <div className="space-y-4">
      <PageHeader title="موارد تکراری" description="این فهرست هنگام ثبت و هر شب با شماره، ایمیل و نام مشابه در همان شهر ساخته می‌شود؛ هر جفت را ادغام کنید یا «تکراری نیست» بزنید." />
      <SegTabs value={entity} onChange={(k) => setEntity(k as "person" | "company")} items={[{ key: "person", label: "اشخاص", icon: UserRound }, { key: "company", label: "شرکت‌ها", icon: Building2 }]} />
      {(list.data ?? []).length === 0 ? <Empty title="مورد تکراری پیدا نشد" hint="همه چیز مرتب است." /> : (
        <Card className="overflow-hidden p-0">
          <table className="w-full text-sm">
            <thead className="bg-card2 text-xs text-hint"><tr>{["رکورد اول", "رکورد دوم", "امتیاز", "دلیل", "تاریخ", ""].map((h) => <th key={h} className="p-3 text-right font-medium">{h}</th>)}</tr></thead>
            <tbody>
              {list.data.map((c: any) => (
                <tr key={c.id} className="border-t border-line transition hover:bg-ov">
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
