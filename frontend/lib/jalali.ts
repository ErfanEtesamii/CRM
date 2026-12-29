// Jalali date helpers (SPEC 2.4). API speaks ISO UTC; the UI shows Jalali in Tehran time.
import dayjs from "dayjs";
import jalaliday from "jalaliday";
import utc from "dayjs/plugin/utc";
import timezone from "dayjs/plugin/timezone";
import { faDigits } from "./fa";

dayjs.extend(jalaliday);
dayjs.extend(utc);
dayjs.extend(timezone);

export const TZ = "Asia/Tehran";
export const MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
export const WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];

export function jDate(iso: string | Date | null | undefined): string {
  if (!iso) return "—";
  return faDigits(dayjs(iso).tz(TZ).calendar("jalali").format("YYYY/MM/DD"));
}

export function jDateTime(iso: string | Date | null | undefined): string {
  if (!iso) return "—";
  return faDigits(dayjs(iso).tz(TZ).calendar("jalali").format("YYYY/MM/DD HH:mm"));
}

/** "1405/09/01" (Jalali) -> "2026-11-22" (ISO date) */
export function jalaliToIso(j: string): string {
  const [y, m, d] = j.split(/[/-]/).map(Number);
  return dayjs(`${y}-${m}-${d}`, { jalali: true } as never).calendar("gregory").format("YYYY-MM-DD");
}

export function ago(iso: string): string {
  const sec = (Date.now() - new Date(iso).getTime()) / 1000;
  if (sec < 60) return "همین الان";
  if (sec < 3600) return `${faDigits(Math.floor(sec / 60))} دقیقه پیش`;
  if (sec < 86400) return `${faDigits(Math.floor(sec / 3600))} ساعت پیش`;
  const days = Math.floor(sec / 86400);
  if (days === 1) return "دیروز";
  if (days < 30) return `${faDigits(days)} روز پیش`;
  if (days < 365) return `${faDigits(Math.floor(days / 30))} ماه پیش`;
  return `${faDigits(Math.floor(days / 365))} سال پیش`;
}

/** «سه‌شنبه، ۸ دی ۱۴۰۵» for the home greeting and the top bar. */
export function todayText(now = dayjs().tz(TZ)) {
  const j = now.calendar("jalali");
  return `${WEEKDAYS[(now.day() + 1) % 7]}، ${faDigits(j.date())} ${MONTHS[j.month()]} ${faDigits(j.year())}`;
}
