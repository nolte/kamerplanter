import { useCallback, useMemo, type ReactNode } from 'react';
import { isApiError } from '@/api/errors';
import { getPlantTimelineEvent, setPlantEventVisibility } from '@/api/endpoints/plantTimeline';
import type { PlantTimelineEvent, PlantTimelineEventDetail } from '@/api/types';
import { isProfileMissing, isWriteConflict } from '../profile/profileErrors';
import { isOutcomeUnknown } from '../profile/profileNotice';
import { useTextHints } from '../profile/useTextHints';

/** `rule`: what the rules of the profile say. */
export type EventChoice = 'rule' | 'public' | 'internal';

/** `followers` shows an event to nobody yet, as `internal` does (F-51). */
export function choiceOf(event: PlantTimelineEvent): EventChoice {
  if (!event.visibility_set_by_hand) return 'rule';
  return event.visibility === 'public' ? 'public' : 'internal';
}

export type ChoiceOutcome =
  | { state: 'saved'; event: PlantTimelineEventDetail }
  /** No clear answer, and something else is stored; the change can still arrive. */
  | { state: 'notSaved'; event: PlantTimelineEventDetail }
  /** No answer, and nobody can say what is stored. */
  | { state: 'unknown' }
  /** They would rather change the texts first. */
  | { state: 'textsFirst' }
  /** Somebody else changed it, or there is nothing left to change: what is on the page is old. */
  | { state: 'conflict' | 'gone' }
  | { state: 'refused'; error: unknown };

interface EventVisibilityChange {
  choose: (eventKey: string, choice: EventChoice) => Promise<ChoiceOutcome>;
  /** To be rendered by whoever uses this. */
  dialog: ReactNode;
}

/** Saves who may see one event (PS-EVT-005), and says what came of it instead of throwing. */
export function useEventVisibility(plantInstanceKey: string): EventVisibilityChange {
  const { askingAboutTexts, dialog } = useTextHints();
  const choose = useCallback(
    async (eventKey: string, choice: EventChoice): Promise<ChoiceOutcome> => {
      try {
        const event = await askingAboutTexts((confirmed) =>
          setPlantEventVisibility(
            plantInstanceKey,
            eventKey,
            choice === 'rule' ? null : choice,
            confirmed,
          ),
        );
        return event === null ? { state: 'textsFirst' } : { state: 'saved', event };
      } catch (error) {
        if (isOutcomeUnknown(error)) {
          try {
            const event = await getPlantTimelineEvent(plantInstanceKey, eventKey);
            return { state: choiceOf(event) === choice ? 'saved' : 'notSaved', event };
          } catch {
            return { state: 'unknown' };
          }
        }
        if (isWriteConflict(error)) return { state: 'conflict' };
        const isGone = isApiError(error) && error.errorCode === 'event.not_found';
        return isGone || isProfileMissing(error) ? { state: 'gone' } : { state: 'refused', error };
      }
    },
    [askingAboutTexts, plantInstanceKey],
  );
  return useMemo(() => ({ choose, dialog }), [choose, dialog]);
}
