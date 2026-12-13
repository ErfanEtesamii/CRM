"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Card as Box } from "@/components/ui";

function StageTimes({ id }: { id: string }) {
  const t = useQuery<any[]>({ queryKey: ["item", id, "stage-times"], queryFn: () => api(`/items/${id}/stage-times`) });
  return (
    <ul className="space-y-1 text-xs">
      {(t.data ?? []).map((s) => <li key={s.stage_id} className="flex justify-between"><span>{s.stage}</span><span>{faDigits(s.days)} روز</span></li>)}
    </ul>
  );
}

export default function OpportunityProfile({ id, profile }: { id: string; profile: any }) {
  const [more, setMore] = useState(false);
  return (
    <Box className="space-y-1 text-sm">
      <p className="font-medium">نمایه فرصت</p>
      <p>تاریخ ایجاد: {jDate(profile.created_at)}</p>
      <p>عمر: {faDigits(profile.age_days)} روز</p>
      <p className={profile.inactive_alert ? "font-bold text-danger" : ""}>روزهای بدون فعالیت: {faDigits(profile.inactive_days)}{profile.rotten_days ? ` (شاخص فاسد: ${faDigits(profile.rotten_days)})` : ""}</p>
      <button className="text-xs text-brand" onClick={() => setMore((m) => !m)}>{more ? "بستن" : "مشاهده بیشتر"}</button>
      {more && <StageTimes id={id} />}
    </Box>
  );
}
