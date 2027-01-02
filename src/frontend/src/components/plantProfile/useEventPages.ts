import { useCallback, useEffect, useMemo, useState } from 'react';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';

export interface EventPage<T> {
  items: T[];
  next_cursor: string | null;
}

export interface EventPages<T> {
  /** `null` until the first page is there. */
  items: T[] | null;
  hasMore: boolean;
  isLoadingMore: boolean;
  /** The first page is being read, also again while an older answer is still shown: nothing continues from that one. */
  isLoadingFirst: boolean;
  /** Which request failed last. What is on the page stays there when it was about older ones. */
  failed: 'first' | 'more' | null;
  /** From the start again. */
  retry: () => void;
  loadMore: () => void;
}

/** The events of a profile, page by page. Another `loadPage` or `version` starts from the beginning. */
export function useEventPages<T>(
  loadPage: (cursor: string | undefined, signal: AbortSignal) => Promise<EventPage<T>>,
  version?: string,
): EventPages<T> {
  const beginLoad = useAbortableLoad();
  const [items, setItems] = useState<T[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [failed, setFailed] = useState<EventPages<T>['failed']>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [isLoadingFirst, setIsLoadingFirst] = useState(true);

  const load = useCallback(
    async (from: string | null) => {
      const ticket = beginLoad();
      setFailed(null);
      setIsLoadingMore(from !== null);
      setIsLoadingFirst(from === null);
      try {
        const page = await loadPage(from ?? undefined, ticket.signal);
        if (!ticket.isCurrent()) return;
        setItems((shown) => (from === null ? page.items : [...(shown ?? []), ...page.items]));
        setCursor(page.next_cursor);
      } catch {
        if (!ticket.isCurrent()) return;
        // After a change the events of before are no longer what the profile shows.
        if (from === null) setItems(null);
        setFailed(from === null ? 'first' : 'more');
      }
      setIsLoadingMore(false);
      setIsLoadingFirst(false);
    },
    [beginLoad, loadPage],
  );

  useEffect(() => {
    void load(null);
  }, [load, version]);

  return useMemo(
    () => ({
      items,
      hasMore: cursor !== null,
      isLoadingMore,
      isLoadingFirst,
      failed,
      retry: () => void load(null),
      loadMore: () => {
        if (cursor !== null && !isLoadingMore && !isLoadingFirst) void load(cursor);
      },
    }),
    [items, cursor, isLoadingMore, isLoadingFirst, failed, load],
  );
}
