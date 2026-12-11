// Shared types and queries for Module 4 (deals and cases share one pipeline_items core).
"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

export type Kind = "deal" | "case";
export const KIND = {
  deal: { one: "معامله", many: "معاملات", base: "/deals", add: "افزودن معامله", quick: "افزودن سریع معامله" },
  case: { one: "کارت", many: "کارت‌ها", base: "/cases", add: "افزودن کارت", quick: "افزودن سریع کارت" },
} as const;

export type Stage = {
  id: string; name: string; emoji?: string | null; description?: string | null; order: number;
  default_probability: number; stagnant_days: number | null; rotten_days: number | null; is_final: boolean;
};
export type Pipeline = { id: string; kind: Kind; name: string; use_probability: boolean; global_rotten_days: number | null; stages: Stage[] };
export type Card = {
  id: string; kind: Kind; number: number; title: string; status: string; status_label: string; masked?: boolean;
  pipeline_id: string; pipeline: string; stage_id: string; stage: string; stage_emoji?: string;
  person_id: string | null; person: string | null; company: string | null; owner_id: string | null; owner: string | null;
  amount: number | null; amount_differs: boolean; probability: number | null; expected_close_date: string | null;
  lines_count: number; tags: { id: string; name: string; color: string }[]; source: string | null;
  created_at: string; age: string; health: { no_next: boolean; overdue: boolean; stagnant: boolean; rotten: boolean; score: number | null };
  next_activity_at: string | null; version: number; stage_progress?: { index: number; total: number } | null;
};
export type Quick = {
  tag_ids?: string[]; no_tag?: boolean; source_ids?: string[]; created_days?: number | null; status?: string[];
  no_activity?: boolean; rotten?: boolean; stagnant?: boolean; owner_ids?: string[];
};

export function usePipelines(kind: Kind) {
  return useQuery<{ items: Pipeline[]; last_used: string | null; can_edit: boolean }>({
    queryKey: ["pipelines", kind], queryFn: () => api(`/pipelines?kind=${kind}`),
  });
}

export function useLookup(name: "tags" | "sources" | "lost-reasons") {
  return useQuery<any[]>({ queryKey: ["lookup", name], queryFn: () => api(`/lookups/${name}`) });
}

export function useUsers() {
  return useQuery<any[]>({ queryKey: ["users"], queryFn: () => api("/users") });
}

export function cleanQuick(q: Quick): Quick | null {
  const out: any = {};
  for (const [k, v] of Object.entries(q)) {
    if (Array.isArray(v) ? v.length : v) out[k] = v;
  }
  return Object.keys(out).length ? out : null;
}
