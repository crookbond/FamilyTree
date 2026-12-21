import { useCallback, useEffect, useRef } from 'react';
import { changesAPI } from '../services/api';

/** How often an open page checks whether anyone changed the family. */
export const CHECK_EVERY_MS = 20_000;

/**
 * Calls onChange when someone (on any device) changes the family. Checks every CHECK_EVERY_MS
 * while the page is on screen, and at once when it comes back on screen or back online, so a
 * phone that was asleep catches up straight away. Returns `sync`: call it after your own change,
 * so that change isn't reported back to you as someone else's.
 */
export function useFamilyChanges(onChange: () => void) {
  const known = useRef<string | null>(null);
  const callback = useRef(onChange);
  callback.current = onChange;

  const check = useCallback(async (report: boolean) => {
    try {
      const { data } = await changesAPI.version();
      const was = known.current;
      known.current = data.version;
      if (report && was !== null && was !== data.version) callback.current();
    } catch {
      /* offline or signed out: try again next time */
    }
  }, []);

  useEffect(() => {
    check(false);
    const visible = () => document.visibilityState === 'visible';
    const timer = window.setInterval(() => visible() && check(true), CHECK_EVERY_MS);
    const onShow = () => visible() && check(true);
    document.addEventListener('visibilitychange', onShow);
    window.addEventListener('focus', onShow);
    window.addEventListener('online', onShow);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onShow);
      window.removeEventListener('focus', onShow);
      window.removeEventListener('online', onShow);
    };
  }, [check]);

  return useCallback(() => check(false), [check]);
}
