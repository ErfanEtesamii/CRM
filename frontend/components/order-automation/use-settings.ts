"use client";
// The order-automation settings, read and saved the same way from every panel that edits a part of them.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useToast } from "@/components/ui";
import type { Save } from "./shared";

export function useOrderSettings() {
  const qc = useQueryClient();
  const toast = useToast();
  const query = useQuery<any>({ queryKey: ["ordersync-settings"], queryFn: () => api("/ordersync/settings") });
  const save: Save = async (patch) => {
    try {
      await api("/ordersync/settings", { method: "PUT", json: patch });
      await qc.invalidateQueries({ queryKey: ["ordersync-settings"] });
      toast.success("ذخیره شد");
      return true;
    } catch (e) { toast.error((e as Error).message); return false; }
  };
  return { query, save };
}
