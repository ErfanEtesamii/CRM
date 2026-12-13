// Shared helpers for the public (no staff login) pages: forms, surveys, support portal, warranty.
"use client";
export async function pcall<T = any>(path: string, init: { method?: string; json?: unknown; form?: FormData; token?: string } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (init.json !== undefined) headers["Content-Type"] = "application/json";
  if (init.token) headers.Authorization = `Bearer ${init.token}`;
  const r = await fetch(`/api/v1${path}`, { method: init.method ?? (init.json !== undefined || init.form ? "POST" : "GET"), headers, body: init.form ?? (init.json !== undefined ? JSON.stringify(init.json) : undefined) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = j?.detail;
    throw Object.assign(new Error(typeof d === "string" ? d : d?.message ?? "خطا در ارتباط با سرور"), { status: r.status });
  }
  return j as T;
}
