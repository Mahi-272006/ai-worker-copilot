import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { api } from '../services/api';
import { finishReports } from '../services/mockBackend';
import type { Snapshot } from '../types';

export interface Toast { id: number; tone: 'success' | 'error'; text: string }

interface Store {
  data: Snapshot | null;
  loadError: string | null;
  online: boolean;
  route: string;
  toasts: Toast[];
  go: (route: string) => void;
  reload: () => void;
  toast: (text: string, tone?: Toast['tone']) => void;
  /** Runs a backend action, applies the returned snapshot, reports failures. */
  run: (action: () => Promise<Snapshot>, success?: string) => Promise<boolean>;
}

const Ctx = createContext<Store | null>(null);
export const useStore = () => useContext(Ctx)!;
const readHash = () => window.location.hash.slice(1) || 'home';

export function StoreProvider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<Snapshot | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [online, setOnline] = useState(navigator.onLine);
  const [route, setRoute] = useState(readHash);
  const [toasts, setToasts] = useState<Toast[]>([]);

  const toast = useCallback((text: string, tone: Toast['tone'] = 'success') => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-2), { id, tone, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4000);
  }, []);

  const reload = useCallback(() => {
    setLoadError(null);
    api.getSnapshot().then(setData, (e: Error) => setLoadError(e.message));
  }, []);

  const go = useCallback((r: string) => {
    setRoute(r);
    try { window.location.hash = r; } catch { /* sandboxed frames may refuse */ }
    document.getElementById('main')?.scrollTo(0, 0);
  }, []);

  const run = useCallback<Store['run']>(async (action, success) => {
    if (!navigator.onLine) { toast('You are offline. Reconnect and try again.', 'error'); return false; }
    try {
      setData(await action());
      if (success) toast(success);
      return true;
    } catch (e) {
      toast((e as Error).message, 'error');
      return false;
    }
  }, [toast]);

  useEffect(() => {
    reload();
    const net = () => setOnline(navigator.onLine);
    const hash = () => setRoute(readHash());
    window.addEventListener('online', net);
    window.addEventListener('offline', net);
    window.addEventListener('hashchange', hash);
    return () => { window.removeEventListener('online', net); window.removeEventListener('offline', net); window.removeEventListener('hashchange', hash); };
  }, [reload]);

  const generating = data?.submissions.some((s) => s.report === 'generating');
  useEffect(() => {
    if (!generating) return;
    const t = setTimeout(() => (import.meta.env.VITE_API_URL ? void api.getSnapshot().then(setData) : setData(finishReports())), 5000);
    return () => clearTimeout(t);
  }, [generating]);

  return <Ctx.Provider value={{ data, loadError, online, route, toasts, go, reload, toast, run }}>{children}</Ctx.Provider>;
}
