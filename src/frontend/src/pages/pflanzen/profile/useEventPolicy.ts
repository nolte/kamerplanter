import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  getPlantEventPolicy,
  resetPlantEventPolicy,
  setPlantEventPolicy,
} from '@/api/endpoints/plantIdentity';
import type { EventPolicy, EventPolicyUpdate } from '@/api/types';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { captureHandledError } from '@/observability/errorTracking';
import { isWriteConflict } from './profileErrors';
import { isOutcomeUnknown } from './profileNotice';

export interface EventPolicyState {
  /** With a change that is still being saved; `null` while nobody knows what is stored. */
  policy: EventPolicy | null;
  failed: boolean;
  isSaving: boolean;
  /** The last change is stored. */
  isSaved: boolean;
  /** The last change was not answered: what is shown was read afterwards, or nothing is. */
  isLookedUp: boolean;
  /** Counts what may have changed what others see. */
  version: number;
  change: (next: EventPolicyUpdate) => void;
  reset: () => Promise<boolean>;
  reload: () => void;
}

/** What a profile tells by itself. Every change is saved at once, one after the other. */
export function useEventPolicy(
  plantInstanceKey: string,
  reportFailure: (error: unknown) => void,
): EventPolicyState {
  const beginLoad = useAbortableLoad();
  const [saved, setSaved] = useState<EventPolicy | null>(null);
  const [wanted, setWanted] = useState<EventPolicyUpdate | null>(null);
  const [failed, setFailed] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isSaved, setIsSaved] = useState(false);
  const [isLookedUp, setIsLookedUp] = useState(false);
  const [version, setVersion] = useState(0);
  const next = useRef<EventPolicyUpdate | null>(null);
  const isBusy = useRef(false);
  /** Of the rules every change is made on: what this page read or saved last. */
  const revision = useRef(0);

  const load = useCallback(async () => {
    const ticket = beginLoad();
    setFailed(false);
    try {
      const found = await getPlantEventPolicy(plantInstanceKey, ticket.signal);
      if (!ticket.isCurrent()) return;
      revision.current = found.revision;
      setSaved(found);
    } catch (error) {
      if (!ticket.isCurrent()) return;
      captureHandledError(error, { source: 'useEventPolicy' });
      setSaved(null);
      setFailed(true);
    }
  }, [beginLoad, plantInstanceKey]);

  useEffect(() => {
    void load();
  }, [load]);

  const save = useCallback(
    async (send: (revision: number) => Promise<EventPolicy>): Promise<boolean> => {
      // What is being read now was stored before this change.
      beginLoad();
      try {
        const stored = await send(revision.current);
        revision.current = stored.revision;
        setSaved(stored);
        setIsLookedUp(false);
        setIsSaved(true);
        return true;
      } catch (error) {
        const isUnknown = isOutcomeUnknown(error);
        setIsSaved(false);
        setIsLookedUp(isUnknown);
        if (!isUnknown) reportFailure(error);
        if (isUnknown || isWriteConflict(error)) await load();
        // Chosen meanwhile, on rules that are not the stored ones.
        next.current = null;
        return false;
      } finally {
        setVersion((count) => count + 1);
      }
    },
    [beginLoad, load, reportFailure],
  );

  const run = useCallback(async (action: () => Promise<boolean>) => {
    isBusy.current = true;
    setIsSaving(true);
    const isDone = await action();
    isBusy.current = false;
    setIsSaving(false);
    setWanted(null);
    return isDone;
  }, []);

  const change = useCallback(
    (update: EventPolicyUpdate) => {
      setWanted(update);
      next.current = update;
      if (isBusy.current) return;
      void run(async () => {
        let isDone = true;
        while (next.current !== null) {
          const sending: EventPolicyUpdate = next.current;
          next.current = null;
          isDone = await save((base) => setPlantEventPolicy(plantInstanceKey, sending, base));
        }
        return isDone;
      });
    },
    [plantInstanceKey, run, save],
  );

  const reset = useCallback(
    async () =>
      !isBusy.current &&
      (await run(() => save((base) => resetPlantEventPolicy(plantInstanceKey, base)))),
    [plantInstanceKey, run, save],
  );

  const reload = useCallback(() => {
    void load().then(() => setVersion((count) => count + 1));
  }, [load]);

  return useMemo(
    () => ({
      policy: saved && wanted ? { ...saved, ...wanted } : saved,
      failed,
      isSaving,
      isSaved,
      isLookedUp,
      version,
      change,
      reset,
      reload,
    }),
    [saved, wanted, failed, isSaving, isSaved, isLookedUp, version, change, reset, reload],
  );
}
