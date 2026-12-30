import { useCallback, useEffect, useRef, useState } from 'react';

export type Role = 'inspector' | 'viewer';
export type Me = { id: number; name: string; email: string; role: Role };
export type Status = { demo: boolean; connected: boolean; few: number; many: number };
export type Verdict = 'good' | 'bad' | 'unsure';
export type Reason = 'dark' | 'bright' | 'blurred' | 'other';
export type Product = { id: number; code: string; name: string; surface: boolean; strict: number; reportAfter: number; active: boolean; taughtAt: string | null; taughtWith: number; own: number[]; photos: number[]; good: number; bad: number; unsure: number; last: number | null };
export type Region = { x: number; y: number; w: number; h: number; score: number };
export type Look = { id: number; productId: number; product: string; at: string; by: string; batch: string; verdict: Verdict; reason: Reason | null; score: number; regions: Region[]; guess: string | null; truth: 'good' | 'bad' | null; name: string | null; judgedBy: string | null; picture: boolean; heat: boolean };
export type Report = { days: { day: string; good: number; bad: number; unsure: number }[]; names: { name: string; count: number }[]; batches: { productId: number; batch: string; good: number; bad: number; unsure: number }[]; judged: { right: number; falseAlarms: number; missed: number; all: number }; notices: { id: number; product: string; batch: string; at: string; bad: number; seen: number; sent: boolean | null; number: number | null }[] };
type Marks = { found: number; faint: number; false: number; apart: number; place: number; plain_found: number; plain_faint: number; plain_false: number; plain_apart: number };
export type Score = Marks & { good: number; damaged: number; faint_ones: number; taught: number; named: number; products: Record<'cap' | 'label' | 'plate' | 'cloth', Marks> };
export type User = { id: number; email: string; name: string; role: Role; active: boolean };
export type Key = { id: number; name: string; start: string; madeAt: string; usedAt: string | null; revoked: boolean };

/** The server sends a code and values. The page turns them into a sentence in the reader's language. */
export class ApiError extends Error {
  constructor(readonly code: string, readonly values: string[] = []) { super(code); }
}

export async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let reply: Response;
  const change = method !== 'GET';
  try {
    reply = await fetch(`/api${path}`, { method, headers: change ? { 'content-type': 'application/json' } : undefined, body: change ? JSON.stringify(body ?? {}) : undefined });
  } catch { throw new ApiError('network'); }
  if (reply.ok) {
    const text = await reply.text();
    if (change) window.dispatchEvent(new Event('data-changed'));
    return (text ? JSON.parse(text) : null) as T;
  }
  if (reply.status === 401) window.dispatchEvent(new Event('signed-out'));
  if (reply.status === 403) throw new ApiError('forbidden');
  if (reply.status === 429) throw new ApiError('tooManyTries');
  if (reply.status >= 500) throw new ApiError('unknown');
  const problem = await reply.json().catch(() => null) as { code?: string; values?: string[] } | null;
  throw new ApiError(problem?.code ?? 'unknown', problem?.values);
}

/** Loads a page's data, and again after every change made here and once a minute for the changes of others. */
export function useApi<T>(path: string | null, every = 60_000) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: ApiError }>({ path });
  const latest = useRef(0);
  const load = useCallback(async () => {
    if (!path) return;
    const mine = ++latest.current;
    try {
      const data = await call<T>('GET', path);
      if (mine === latest.current) setState({ path, data });
    } catch (e) {
      // Keep the last good figures on screen through a short break.
      if (mine === latest.current) setState((s) => (s.path === path && s.data && (e as ApiError).code === 'network' ? s : { path, error: e as ApiError }));
    }
  }, [path]);
  useEffect(() => {
    void load();
    const again = () => { if (!document.hidden) void load(); };
    const timer = setInterval(again, every);
    window.addEventListener('data-changed', again);
    return () => { clearInterval(timer); window.removeEventListener('data-changed', again); latest.current++; };
  }, [load, every]);
  const current = state.path === path ? state : { path, data: undefined, error: undefined };
  return { data: current.data, error: current.error, reload: load };
}


export const asBase64 = (file: Blob) => new Promise<string>((done, fail) => { const r = new FileReader(); r.onload = () => done(String(r.result).split(',')[1] ?? ''); r.onerror = () => fail(new ApiError('picture.broken')); r.readAsDataURL(file); });
