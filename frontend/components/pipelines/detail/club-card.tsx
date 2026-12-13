"use client";
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, Card as Box, Num, useToast } from "@/components/ui";

export default function ClubCard({ itemId, personId }: { itemId: string; personId: string }) {
  const card = useQuery<any>({ queryKey: ["club", "person", personId], queryFn: () => api(`/club/person/${personId}`) });
  const preview = useQuery<any>({ queryKey: ["club", "preview-earn", itemId], queryFn: () => api(`/club/preview-earn?item_id=${itemId}`) });
  const [enrolling, setEnrolling] = useState(false);
  const qc = useQueryClient();
  const toast = useToast();
  if (card.isLoading || preview.isLoading) return null;
  const member = card.data;
  const pv = preview.data;
  if (!pv?.channel_eligible) return null;
  return (
    <Box className="space-y-2 text-sm">
      <p className="font-medium">باشگاه مشتریان</p>
      {member ? (
        <div className="flex items-center justify-between">
          <Badge tone="brand">{member.tier.name}</Badge>
          <span className="text-xs text-hint">امتیاز موجود: <Num>{member.points_available}</Num></span>
        </div>
      ) : (
        <p className="text-xs text-hint">این شخص هنوز عضو باشگاه نیست.</p>
      )}
      {pv.points > 0 && (
        <p className="text-xs text-hint">
          این معامله <Num>{pv.points}</Num> امتیاز به {pv.tier_name} اضافه می‌کند{pv.first_purchase_bonus ? " (شامل جایزه اولین خرید)" : ""}.
        </p>
      )}
      {!member && (
        <Button
          variant="outline"
          disabled={enrolling}
          onClick={async () => {
            setEnrolling(true);
            try {
              await api(`/club/person/${personId}/enroll`, { method: "POST" });
              qc.invalidateQueries({ queryKey: ["club", "person", personId] });
              toast.success("به باشگاه مشتریان اضافه شد");
            } catch (e) {
              toast.error(e instanceof ApiError ? e.message : "خطا در عضویت");
            } finally {
              setEnrolling(false);
            }
          }}
        >
          عضویت در باشگاه
        </Button>
      )}
      {member && <Link href={`/club-admin/members/${member.id}`} className="text-xs text-brand">مشاهده در باشگاه</Link>}
    </Box>
  );
}
