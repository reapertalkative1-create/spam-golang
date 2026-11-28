import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";

interface Options { interval?: number; enabled?: boolean }
export interface QueryState<T> { data: T | undefined; error: ApiError | undefined; loading: boolean; refreshing: boolean; reload: () => void }

/** Loads data, keeps the previous result while refreshing (no flicker), optionally polls while the tab is visible. */
export function useQuery<T>(fetcher: (signal: AbortSignal) => Promise<T>, deps: unknown[], opts: Options = {}): QueryState<T> {
  const { interval, enabled = true } = opts;
  const [data, setData] = useState<T>();
  const [error, setError] = useState<ApiError>();
  const [loading, setLoading] = useState(enabled);
  const [refreshing, setRefreshing] = useState(false);
  const [tick, setTick] = useState(0);
  const fetchRef = useRef(fetcher);
  fetchRef.current = fetcher;
  const hasData = useRef(false);

  useEffect(() => {
    if (!enabled) {
      setLoading(false);
      setRefreshing(false);
      return;
    }
    let active: AbortController | undefined;
    let timer: number | undefined;
    let cancelled = false;
    function schedule() {
      window.clearTimeout(timer);
      if (interval && !cancelled && document.visibilityState === "visible") {
        timer = window.setTimeout(() => void fetchData(), interval);
      }
    }
    async function fetchData() {
      if (active || cancelled) return;
      const ctl = new AbortController();
      active = ctl;
      if (hasData.current) setRefreshing(true); else setLoading(true);
      try {
        const result = await fetchRef.current(ctl.signal);
        if (ctl.signal.aborted) return;
        setData(result);
        setError(undefined);
        hasData.current = true;
      } catch (e) {
        if (!ctl.signal.aborted && (e as Error)?.name !== "AbortError") {
          setError(e instanceof ApiError ? e : new ApiError(0, "unknown", "Đã xảy ra lỗi không xác định."));
        }
      } finally {
        active = undefined;
        if (!ctl.signal.aborted) {
          setLoading(false);
          setRefreshing(false);
          schedule();
        }
      }
    }
    function visibilityChanged() {
      window.clearTimeout(timer);
      if (document.visibilityState === "visible") void fetchData();
    }
    void fetchData();
    if (interval) document.addEventListener("visibilitychange", visibilityChanged);
    return () => {
      cancelled = true;
      active?.abort();
      window.clearTimeout(timer);
      if (interval) document.removeEventListener("visibilitychange", visibilityChanged);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick, enabled, interval]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, refreshing, reload };
}

export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => { const id = window.setTimeout(() => setV(value), ms); return () => clearTimeout(id); }, [value, ms]);
  return v;
}
