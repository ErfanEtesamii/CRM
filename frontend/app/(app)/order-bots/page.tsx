"use client";
import Messenger from "@/components/order-automation/bots";
import { useOrderSettings } from "@/components/order-automation/use-settings";
import { Empty, ListSkeleton, Panel } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

export default function OrderBots() {
  const { query, save } = useOrderSettings();
  const cfg = query.data?.settings;
  return (
    <div>
      <PageHeader title="ربات سفارش‌ها" description="سفارش‌های تازه و گزارش‌ها به تلگرام، بله یا هر دو می‌روند. توکن و گروه‌ها را اینجا بدهید." />
      {query.error ? <Empty title="دسترسی ندارید" hint={(query.error as Error).message} /> : !cfg ? <ListSkeleton rows={6} /> : (
        <Panel><Messenger name="telegram" title="تلگرام" value={cfg.telegram} save={save} /><Messenger name="bale" title="بله" value={cfg.bale} save={save} /></Panel>
      )}
    </div>
  );
}
