"use client";
import { faDigits } from "@/lib/fa";
import { Card as Box, Tip } from "@/components/ui";
import type { ActivityUI } from "@/components/activities/activity-ui";
import ActivityCard, { SectionPill } from "@/components/activities/activity-card";

export default function PlannedActivities({ planned, isOpen, ui }: { planned: any[]; isOpen: boolean; ui: ActivityUI }) {
  return (
    <Box>
      <h2 className={planned.length ? "mb-2 text-sm font-bold" : "text-sm font-bold"} data-testid="planned-title"><Tip text={isOpen ? "هر مورد باز باید یک قدم بعدی داشته باشد." : undefined}>قدم بعدی</Tip> <span className="ms-1 text-xs font-normal text-hint">{planned.length ? faDigits(planned.length) : "ندارد"}</span></h2>
      {planned.length === 0
        ? null
        : <div className="space-y-3">{planned.map((a: any) => <ActivityCard key={a.id} a={a} ui={ui} />)}</div>}
    </Box>
  );
}
