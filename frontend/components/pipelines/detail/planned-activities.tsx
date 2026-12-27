"use client";
import { faDigits } from "@/lib/fa";
import { Card as Box, Empty } from "@/components/ui";
import type { ActivityUI } from "@/components/activities/activity-ui";
import ActivityCard, { SectionPill } from "@/components/activities/activity-card";

export default function PlannedActivities({ planned, isOpen, ui }: { planned: any[]; isOpen: boolean; ui: ActivityUI }) {
  return (
    <Box>
      <p className="mb-2 font-medium" data-testid="planned-title">فعالیت‌های برنامه‌ریزی شده ({faDigits(planned.length)})</p>
      {planned.length === 0
        ? <Empty title="فعالیت برنامه‌ریزی‌شده‌ای نیست" hint={isOpen ? "هر مورد باز باید یک قدم بعدی داشته باشد." : undefined} />
        : <div className="space-y-3">{planned.map((a: any) => <ActivityCard key={a.id} a={a} ui={ui} />)}</div>}
    </Box>
  );
}
