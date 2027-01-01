"use client";
// Club dashboard + member list (SPEC 8.x). The blocks live in components/club/dashboard.
import { useEffect, useState } from "react";
import Link from "next/link";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Gift } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card, CardSkeleton, Empty, ErrorState, cn } from "@/components/ui";
import { Hero } from "@/components/club/dashboard/hero";
import { Members } from "@/components/club/dashboard/members";
import { Campaigns, Kpis, Liability, Tiers, TopMembers } from "@/components/club/dashboard/overview";
import { NO_FILTER, type Filter } from "@/components/club/dashboard/shared";

export default function ClubDashboard() {
  const [days, setDays] = useState(30);
  const [q, setQ] = useState("");
  const [f, setF] = useState<Filter>(NO_FILTER);
  const [page, setPage] = useState(1);
  const d = useQuery<any>({ queryKey: ["club-dash", days], queryFn: () => api(`/club/dashboard?days=${days}`), placeholderData: keepPreviousData });

  const set = (patch: Partial<Filter>) => { setF((old) => ({ ...old, ...patch })); setPage(1); };
  const search = (v: string) => { setQ(v); setPage(1); };
  const reset = () => { setF(NO_FILTER); search(""); };
  /** a click on a figure replaces the filter and brings the list into view */
  const pick = (patch: Partial<Filter>) => {
    setF({ ...NO_FILTER, ...patch }); search("");
    document.getElementById("club-members")?.scrollIntoView({ behavior: "smooth" });
  };

  // «طرح باشگاه» links here with a group and a tier already chosen
  useEffect(() => {
    const url = new URLSearchParams(window.location.search);
    const segment = url.get("segment") ?? "", tier = url.get("tier") ?? "";
    if (!segment && !tier) return;
    setF({ ...NO_FILTER, segment, tier });
  }, []);
  const linked = !!d.data && (f.segment !== "" || f.tier !== "");
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    if (scrolled || !linked || !window.location.search) return;
    setScrolled(true);
    document.getElementById("club-members")?.scrollIntoView();
  }, [linked, scrolled]);

  const params = new URLSearchParams({ q, page: String(page) });
  if (f.tier) params.set("tier_id", f.tier);
  if (f.from) params.set("date_from", f.from);
  if (f.to) params.set("date_to", f.to);
  if (f.min) params.set("min_amount", String(Number(f.min) * 10));   // API speaks Rials
  if (f.max) params.set("max_amount", String(Number(f.max) * 10));
  if (f.segment) params.set("segment", f.segment);
  if (f.omin) params.set("min_orders", f.omin);
  if (f.omax) params.set("max_orders", f.omax);
  if (Number(f.idle) > 0) params.set("inactive_days", f.idle);
  if (Number(f.joined) > 0) params.set("joined_days", f.joined);
  if (f.month) params.set("birth_month", f.month);
  const ms = useQuery<any>({ queryKey: ["club-members", params.toString()], queryFn: () => api(`/club/members?${params}`), placeholderData: keepPreviousData });

  const x = d.data;
  const noMembers = !!x && x.active_members === 0;

  return (
    <div className="club space-y-4 xl:space-y-6">
      <Hero days={days} onDays={setDays} data={x} />

      {d.isLoading && <CardSkeleton n={6} />}
      {d.isError && <Card><ErrorState onRetry={() => d.refetch()} /></Card>}
      {noMembers && <Card tone="flat"><Empty icon={<Gift size={22} />} title="هنوز عضوی در باشگاه نیست"
        hint="مشتری با اولین «فروش حضوری»، یا با دکمه‌ی «عضویت در باشگاه» در صفحه‌ی معامله، عضو می‌شود. قواعد امتیاز و سطح‌ها را در تنظیمات باشگاه ببینید."
        action={<Link href="/club-admin/in-person"><Button>ثبت اولین فروش حضوری</Button></Link>} /></Card>}

      {x && !noMembers && <>
        <Kpis x={x} days={days} pick={pick} />
        {/* 12-column grid; a block without a neighbour takes the whole row, so there is never an empty half */}
        <div className="grid grid-cols-12 gap-4 xl:gap-6">
          <div className={cn("col-span-12 *:h-full", x.top_members?.length > 0 && "xl:col-span-7")}><Tiers rows={x.members_by_tier ?? []} selected={f.tier} pick={pick} /></div>
          {x.top_members?.length > 0 && <div className="col-span-12 *:h-full xl:col-span-5"><TopMembers rows={x.top_members} /></div>}
          {/* the campaign list is the tall one, so it takes the wide column and the liability figures stack beside it */}
          {x.campaigns?.length > 0 && <div className="col-span-12 *:h-full xl:col-span-8"><Campaigns rows={x.campaigns} /></div>}
          <div className={cn("col-span-12 *:h-full", x.campaigns?.length > 0 && "xl:col-span-4")}><Liability l={x.liability} stack={x.campaigns?.length > 0} /></div>
        </div>
      </>}

      <Members q={q} setQ={search} f={f} set={set} reset={reset} data={ms.data} loading={ms.isLoading} page={page} setPage={setPage} />
    </div>
  );
}
