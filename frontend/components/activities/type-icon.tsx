"use client";
import { BookOpen, CheckSquare, FileText, MessageCircle, MessageSquare, Phone, PhoneForwarded, PhoneMissed, Smile, Truck, Users, Wallet } from "lucide-react";

const ICONS: Record<string, any> = {
  phone: Phone, "phone-forwarded": PhoneForwarded, "phone-missed": PhoneMissed, users: Users, "book-open": BookOpen,
  "message-circle": MessageCircle, "message-square": MessageSquare, "file-text": FileText, wallet: Wallet, truck: Truck,
  smile: Smile, task: CheckSquare,
};
export const ICON_NAMES = Object.keys(ICONS);

export default function TypeIcon({ icon, color, size = 16, label }: { icon?: string; color?: string; size?: number; label?: string }) {
  const I = ICONS[icon || "task"] || CheckSquare;
  return <I size={size} style={{ color }} aria-label={label} aria-hidden={!label} />;
}
