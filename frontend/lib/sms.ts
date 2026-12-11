"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export const useSmsMeta = () => useQuery<any>({ queryKey: ["sms-meta"], queryFn: () => api("/sms/meta"), staleTime: 60_000 });
export const useSmsLines = () => useQuery<{ items: any[] }>({ queryKey: ["sms-lines"], queryFn: () => api("/sms/lines") });
export const useSmsTemplates = () => useQuery<{ items: any[] }>({ queryKey: ["sms-templates"], queryFn: () => api("/sms/templates") });
export const useSmsCounts = () => useQuery<any>({ queryKey: ["sms-counts"], queryFn: () => api("/sms/counts"), refetchInterval: 20_000 });

export const MSG_TONE: Record<string, "stone" | "green" | "red" | "amber" | "brand"> = {
  queued: "amber", sent: "brand", delivered: "green", failed: "red", received: "stone", pending_review: "amber", draft: "stone", cancelled: "stone",
};
export const BATCH_TONE: Record<string, "stone" | "green" | "red" | "amber" | "brand"> = {
  draft: "stone", awaiting_approval: "amber", approved: "brand", sending: "brand", paused: "amber", stopped_on_error: "red", done: "green",
};
