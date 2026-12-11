// API client: bearer token + automatic refresh-token rotation.
"use client";

const ACCESS = "crm.access";
const REFRESH = "crm.refresh";

export class ApiError extends Error {
  constructor(public status: number, public detail: any) {
    super(typeof detail === "string" ? detail : detail?.message || "خطا در ارتباط با سرور");
  }
}

function store(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function setTokens(access: string, refresh: string) {
  store()?.setItem(ACCESS, access);
  store()?.setItem(REFRESH, refresh);
}

export function clearTokens() {
  store()?.removeItem(ACCESS);
  store()?.removeItem(REFRESH);
}

export function hasToken() {
  return !!store()?.getItem(ACCESS);
}

let refreshing: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  const rt = store()?.getItem(REFRESH);
  if (!rt) return false;
  refreshing ??= fetch("/api/v1/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: rt }),
  })
    .then(async (r) => {
      if (!r.ok) return false;
      const j = await r.json();
      setTokens(j.access_token, j.refresh_token);
      return true;
    })
    .finally(() => (refreshing = null));
  return refreshing;
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  const token = store()?.getItem(ACCESS);
  if (token) headers.Authorization = `Bearer ${token}`;
  let body = init.body;
  if (init.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.json);
  }
  const r = await fetch(`/api/v1${path}`, { ...init, headers, body });
  if (r.status === 401 && retry && (await tryRefresh())) return api<T>(path, init, false);
  if (r.status === 401) {
    clearTokens();
    if (typeof window !== "undefined" && !location.pathname.startsWith("/login")) location.href = "/login";
  }
  if (!r.ok) {
    let detail: any = null;
    try {
      detail = (await r.json()).detail;
    } catch {}
    throw new ApiError(r.status, detail);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}

export async function login(email: string, password: string) {
  const j = await api<{ access_token: string; refresh_token: string }>("/auth/login", {
    method: "POST",
    json: { email, password },
  }, false);
  setTokens(j.access_token, j.refresh_token);
}

export async function logout() {
  try {
    await api("/auth/logout", { method: "POST" }, false);
  } finally {
    clearTokens();
    location.href = "/login";
  }
}

/** Downloads a protected file (export, error file) with the bearer token. */
export async function download(path: string, filename: string) {
  const token = store()?.getItem(ACCESS);
  const r = await fetch(`/api/v1${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!r.ok) {
    let detail: any = null;
    try { detail = (await r.json()).detail; } catch {}
    throw new ApiError(r.status, detail);
  }
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Multipart upload (import files). */
export async function upload<T = any>(path: string, file: File): Promise<T> {
  const fd = new FormData();
  fd.append("file", file);
  return api<T>(path, { method: "POST", body: fd });
}

/** Fetches a protected text/blob (HTML preview, PDF) with the bearer token. */
export async function apiBlob(path: string, init: RequestInit & { json?: unknown } = {}): Promise<Blob> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  const token = store()?.getItem(ACCESS);
  if (token) headers.Authorization = `Bearer ${token}`;
  let body = init.body;
  if (init.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(init.json); }
  const r = await fetch(`/api/v1${path}`, { ...init, headers, body });
  if (!r.ok) {
    let detail: any = null;
    try { detail = (await r.json()).detail; } catch {}
    throw new ApiError(r.status, detail);
  }
  return r.blob();
}
