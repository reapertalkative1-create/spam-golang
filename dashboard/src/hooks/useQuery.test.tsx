import {act, renderHook} from '@testing-library/react';
import {afterEach, expect, it, vi} from 'vitest';
import {useQuery} from './useQuery';

afterEach(() => vi.useRealTimers());

it('lets a slow poll finish before scheduling another request', async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn((signal: AbortSignal) => new Promise<number>((resolve, reject) => {
    const timer = setTimeout(() => resolve(42), 8000);
    signal.addEventListener('abort', () => {
      clearTimeout(timer);
      reject(new DOMException('aborted', 'AbortError'));
    }, {once:true});
  }));
  const hook = renderHook(() => useQuery(fetcher, [], {interval:5000}));
  await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
  expect(fetcher).toHaveBeenCalledTimes(1);
  await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
  expect(hook.result.current.data).toBe(42);
  await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
  expect(fetcher).toHaveBeenCalledTimes(2);
  hook.unmount();
  expect(vi.getTimerCount()).toBe(0);
});

it('ignores a late result after the user changes the query', async () => {
  const pending = new Map<string, (v: string) => void>();
  const hook = renderHook(({key}) => useQuery(() => new Promise<string>(resolve => pending.set(key,resolve)), [key]), {initialProps:{key:'first'}});
  hook.rerender({key:'second'});
  await act(async () => { pending.get('second')!('current'); });
  await act(async () => { pending.get('first')!('stale'); });
  expect(hook.result.current.data).toBe('current');
});
