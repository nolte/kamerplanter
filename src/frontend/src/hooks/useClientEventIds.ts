import { useMemo, useRef } from 'react';
import { isApiError } from '@/api/errors';
import { newClientEventId } from '@/features/gardenPlanner/offline/clientEventId';

interface Attempt {
  id: string;
  content: string;
  /** No answer came back at least once: the server may have stored it. */
  maybeStored: boolean;
}

/**
 * The `client_event_id` of something the user may send more than once and that must be stored once (#3493).
 *
 * `entry` names what is being confirmed. Its id stays the same over every repeat until {@link done}. Changed `content`
 * gets a new id only while the server has refused everything sent so far; after a lost answer the old one stays, so
 * that the server can say that it is stored already instead of storing a second one. Keep the hook above what the
 * user can close, or the id is gone with it.
 */
export function useClientEventIds() {
  const attempts = useRef(new Map<string, Attempt>());

  return useMemo(
    () => ({
      idFor(entry: string, content = ''): string {
        const previous = attempts.current.get(entry);
        if (previous && (previous.maybeStored || previous.content === content)) return previous.id;
        const id = newClientEventId();
        attempts.current.set(entry, { id, content, maybeStored: false });
        return id;
      },
      failed(entry: string, error: unknown): void {
        const attempt = attempts.current.get(entry);
        if (attempt && !(isApiError(error) && error.statusCode < 500)) attempt.maybeStored = true;
      },
      /** What was sent when an answer was lost and nothing has settled it since; `null` otherwise. */
      unresolved(entry: string): string | null {
        const attempt = attempts.current.get(entry);
        return attempt?.maybeStored ? attempt.content : null;
      },
      /** Stored, or the user begins another one: what comes next gets a new id. */
      done(entry: string): void {
        attempts.current.delete(entry);
      },
    }),
    [],
  );
}

export type ClientEventIds = ReturnType<typeof useClientEventIds>;
