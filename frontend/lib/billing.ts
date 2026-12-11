"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export type Line = {
  product_id?: string | null; title: string; code?: string | null; unit?: string | null; qty: number | string; unit_price: number | string;
  discount_type: string; discount_value: number | string; tax_percent: number | string;
};
export const emptyLine = (tax = 0): Line => ({ product_id: null, title: "", qty: 1, unit_price: 0, discount_type: "amount", discount_value: 0, tax_percent: tax });

export function useBillingSettings() {
  return useQuery({ queryKey: ["billing-settings"], queryFn: () => api<any>("/billing/settings"), staleTime: 60_000 });
}

export const QUOTE_TONE: Record<string, "stone" | "green" | "red" | "amber" | "brand"> = {
  draft: "stone", pending_approval: "amber", sent: "brand", viewed: "brand", accepted: "green", rejected: "red", expired: "red", superseded: "stone",
  issued: "brand", partially_paid: "amber", paid: "green", void: "red",
};
export const PAY_TONE: Record<string, "stone" | "green" | "red" | "amber" | "brand"> = {
  scheduled: "stone", paid: "green", overdue: "red", bounced: "red", cancelled: "stone",
};
