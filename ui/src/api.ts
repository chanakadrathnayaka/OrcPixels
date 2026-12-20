import { useEffect, useState } from "preact/hooks";

export class ApiError extends Error {}

export async function api<T = any>(path: string, body?: unknown, method?: string): Promise<T> {
  const init: RequestInit = { method: method ?? (body === undefined ? "GET" : "POST") };
  if (body !== undefined) {
    init.headers = { "content-type": "application/json" };
    init.body = JSON.stringify(body);
  }
  const r = await fetch(path, init);
  const text = await r.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { /* not JSON */ }
  if (!r.ok) throw new ApiError((data && (data.detail ?? data.message)) || r.statusText || `HTTP ${r.status}`);
  return data as T;
}

export type Dash = {
  connected: boolean;
  name: string | null;
  link: any;
  now: { kind: string; name: string | null; detail: string | null; offline?: string };
  display: { id: string | null; label: string | null; width: number; height: number };
  live: { enabled: boolean; state: string; label: string; source: string; name: string } | null;
  last_error: string | null;
  rotate_180: boolean;
  auto: { enabled: boolean; available: boolean };
};

export type Status = { brightness: number | null; power: boolean | null; address: string | null; device_info: any };

/** Poll a JSON endpoint; `error` is set while the last request failed. */
export function usePoll<T>(path: string, ms: number, key = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let stop = false;
    let timer: number | undefined;
    const tick = async () => {
      try {
        const d = await api<T>(path);
        if (!stop) { setData(d); setError(null); }
      } catch (e) {
        if (!stop) setError((e as Error).message);
      }
      if (!stop) timer = window.setTimeout(tick, ms);
    };
    tick();
    return () => { stop = true; window.clearTimeout(timer); };
  }, [path, ms, key]);
  return { data, error };
}

/** Run an action, surfacing a failure message instead of throwing. */
export function useAction() {
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true);
    try { const r = await fn(); setErr(null); return r; }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  };
  return { err, busy, run };
}
