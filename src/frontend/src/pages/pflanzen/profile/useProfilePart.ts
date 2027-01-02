import { useCallback, useEffect, useMemo, useState } from 'react';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { captureHandledError } from '@/observability/errorTracking';
import { isProfileMissing } from './profileErrors';

export interface ProfilePart<T> {
  /** `undefined`: not read yet, or there is no profile. */
  data: T | undefined;
  failed: boolean;
  retry: () => void;
}

/** One thing the server says about a profile. `read` has to be stable; `version` reads it again after a change. */
export function useProfilePart<T>(
  read: (signal: AbortSignal) => Promise<T>,
  { version, enabled = true }: { version?: string; enabled?: boolean } = {},
): ProfilePart<T> {
  const beginLoad = useAbortableLoad();
  const [data, setData] = useState<T | undefined>(undefined);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    if (!enabled) return;
    const ticket = beginLoad();
    setFailed(false);
    try {
      const found = await read(ticket.signal);
      if (ticket.isCurrent()) setData(() => found);
    } catch (error) {
      if (!ticket.isCurrent()) return;
      setData(undefined);
      if (isProfileMissing(error)) return;
      captureHandledError(error, { source: 'useProfilePart' });
      setFailed(true);
    }
  }, [beginLoad, read, enabled]);

  useEffect(() => {
    void load();
  }, [load, version]);

  return useMemo(() => ({ data, failed, retry: () => void load() }), [data, failed, load]);
}
