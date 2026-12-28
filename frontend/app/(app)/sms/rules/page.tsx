"use client";
import { useState } from "react";
import { faDigits } from "@/lib/fa";
import SmsSettings from "@/components/order-automation/sms-settings";
import { SMS_BUTTONS, type Save } from "@/components/order-automation/shared";
import { useOrderSettings } from "@/components/order-automation/use-settings";
import { Button, Card, Empty, ListSkeleton, Switch } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

/** Which actions the order SMS panel offers, here and in the bot. */
function Buttons({ hidden: saved, save }: { hidden: string[]; save: Save }) {
  const [hidden, setHidden] = useState(saved);
  return (
    <Card title="دکمه‌های پنل ارسال (در CRM و ربات)" className="space-y-3" summary={saved.length ? `${faDigits(SMS_BUTTONS.length - saved.length)} از ${faDigits(SMS_BUTTONS.length)} روشن` : "همه روشن"}>
      <ul className="grid gap-1.5 sm:grid-cols-2">{SMS_BUTTONS.map(([key, label]) => (
        <li key={key} className="flex items-center gap-3 rounded-xl bg-ov px-3 py-2 text-sm">
          <Switch label={label} checked={!hidden.includes(key)} onChange={(on) => setHidden(on ? hidden.filter((k) => k !== key) : [...hidden, key])} />
          <span>{label}</span>
        </li>
      ))}</ul>
      <Button onClick={() => save({ customer_sms: { hidden_buttons: hidden } })}>ذخیره‌ی دکمه‌ها</Button>
    </Card>
  );
}

export default function OrderSmsRules() {
  const { query, save } = useOrderSettings();
  const cfg = query.data?.settings;
  return (
    <div className="max-w-6xl space-y-4">
      <PageHeader title="متن و قواعد پیامک سفارش‌ها" description="پیامک ۱ به مشتری، پیامک اکسپرس به همکاران، و دکمه‌هایی که پنل ارسال نشان می‌دهد." className="!mb-0" />
      {query.error ? <Empty title="دسترسی ندارید" hint={(query.error as Error).message} /> : !cfg ? <ListSkeleton rows={6} /> : <>
        <SmsSettings s={cfg} save={save} />
        <Buttons hidden={cfg.customer_sms.hidden_buttons} save={save} />
      </>}
    </div>
  );
}
