// Module 5 shared types, queries and Jalali date helpers for activities and the calendar.
"use client";
import dayjs from "dayjs";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { MONTHS, TZ, WEEKDAYS } from "@/lib/jalali";

export type ActType = {
  id: string; name: string; icon: string; color: string; default_duration_min: number; is_contact: boolean;
  outcomes: { value: string; label: string }[];
};
export type Activity = {
  id: string; title: string; done: boolean; type: { id: string; name: string; icon: string; color: string } | null;
  due_date: string; due_time: string | null; due_at: string; duration_min: number; overdue: boolean;
  has_description: boolean; comments: number; postponed_count: number; chronic_delay: boolean; recurring: boolean;
  requires_result: boolean; result: string | null; owner: { id: string; name: string };
  person: { id: string; name: string; mobile: string | null } | null; company: { id: string; name: string } | null;
  deal: { id: string; title: string; number: number } | null; case: { id: string; title: string; number: number } | null;
  can_edit: boolean; done_at: string | null; source: string;
  description: string | null; created_at: string; created_by_name: string | null; done_by_name: string | null;
};

export function useActivityTypes() {
  return useQuery<{ types: ActType[]; outcomes: Record<string, string>; channels: Record<string, string>; postpone: Record<string, string> }>({
    queryKey: ["activity-types"], queryFn: () => api("/activity-types"), staleTime: 60_000,
  });
}

export function useCanned() {
  return useQuery<any[]>({ queryKey: ["canned-notes"], queryFn: () => api("/canned-notes"), staleTime: 60_000 });
}

// ---------- dates (ISO yyyy-mm-dd, Gregorian, interpreted as Tehran calendar days) ----------

export function todayIso(): string {
  return dayjs().tz(TZ).format("YYYY-MM-DD");
}

export function addDays(iso: string, n: number): string {
  return dayjs(iso).add(n, "day").format("YYYY-MM-DD");
}

/** "2026-12-11" -> "۱۴۰۵/۰۹/۲۰" */
export function isoToJ(iso: string, digits = true): string {
  const s = dayjs(iso).calendar("jalali").format("YYYY/MM/DD");
  return digits ? faDigits(s) : s;
}

export function jParts(iso: string) {
  const d = dayjs(iso).calendar("jalali");
  return { y: d.year(), m: d.month() + 1, d: d.date() };
}

/** Saturday-first weekday index 0..6 */
export function weekdayIdx(iso: string): number {
  return (dayjs(iso).day() + 1) % 7;
}

export function weekStart(iso: string): string {
  return addDays(iso, -weekdayIdx(iso));
}

export function dayLabel(iso: string): string {
  const { m, d } = jParts(iso);
  return `${WEEKDAYS[weekdayIdx(iso)]} ${faDigits(d)} ${MONTHS[m - 1]}`;
}

export function monthTitle(iso: string): string {
  const { y, m } = jParts(iso);
  return `${MONTHS[m - 1]} ${faDigits(y)}`;
}

/** First day (ISO) of the Jalali month that contains iso. */
export function monthStart(iso: string): string {
  return addDays(iso, 1 - jParts(iso).d);
}

export function addJMonths(iso: string, n: number): string {
  const s = monthStart(iso);
  // walk by 15 days from the 1st to cross exactly n month borders
  let cur = s;
  const step = n > 0 ? 1 : -1;
  for (let i = 0; i < Math.abs(n); i++) {
    cur = monthStart(addDays(cur, step > 0 ? 32 : -1));
  }
  return cur;
}

/** 6x7 Saturday-first grid for the Jalali month of iso. */
export function monthGrid(iso: string): string[] {
  const start = weekStart(monthStart(iso));
  return Array.from({ length: 42 }, (_, i) => addDays(start, i));
}

export function timeText(a: { due_time: string | null }) {
  return a.due_time ? faDigits(a.due_time) : "بدون ساعت";
}

export const DAY_CODES = [["SA", "شنبه"], ["SU", "یکشنبه"], ["MO", "دوشنبه"], ["TU", "سه‌شنبه"], ["WE", "چهارشنبه"], ["TH", "پنجشنبه"], ["FR", "جمعه"]];
