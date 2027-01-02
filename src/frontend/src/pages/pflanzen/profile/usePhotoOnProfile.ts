import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { getPlantIdentity } from '@/api/endpoints/plantIdentity';
import type { UploadedPlantPhoto } from '@/api/endpoints/plantPhotos';
import type { PlantTimelineEvent } from '@/api/types';
import { useNotification } from '@/hooks/useNotification';
import { captureHandledError } from '@/observability/errorTracking';
import { useEventVisibility } from '../timeline/useEventVisibility';
import { isProfileMissing, profileErrorKey } from './profileErrors';

/** Where a new photo can be seen, besides the garden. */
export type PhotoPlace =
  | 'shown'
  /** One tap away from being shown. */
  | 'hidden'
  /** Only the garden sees the profile. */
  | 'unseen'
  /** The profile is paused, blocked or an archive. */
  | 'resting'
  /** Its day says more than the profile does. */
  | 'date'
  /** Not in the history yet. */
  | 'unknown'
  /** The profile could not be read. */
  | 'unchecked'
  /** It was to be shown, and the plant has no profile any more. */
  | 'gone';

type ProfileEvent = NonNullable<UploadedPlantPhoto['profile_event']>;

export interface PhotoOnProfile {
  /** `null`: nothing to say, as for a plant without a profile. */
  place: PhotoPlace | null;
  /** i18n key of why the last choice did not work. */
  problemKey: string | null;
  isSaving: boolean;
  /** Says where the photo can be seen. `release`: the person has already said that it is to be shown. */
  report: (photo: UploadedPlantPhoto, options?: { release: boolean }) => Promise<void>;
  choose: (choice: 'public' | 'internal') => Promise<void>;
  /** Looks at the profile again, and then does what was asked for with the photo. */
  retry: () => Promise<void>;
  dismiss: () => void;
  /** To be rendered by whoever uses this. */
  dialog: ReactNode;
}

const TEXTS = 'pages.plantIdentity.photo';

function placeOf(
  event: Pick<PlantTimelineEvent, 'effective_visibility' | 'hidden_because'>,
  isProfileSeen: boolean,
): PhotoPlace {
  if (event.effective_visibility === 'public') return 'shown';
  if (event.hidden_because === 'waiting') return 'resting';
  if (event.hidden_because === 'profile' || !isProfileSeen) return 'unseen';
  return event.hidden_because === 'date' ? 'date' : 'hidden';
}

/** After an upload: whether the photo is on the profile of the plant, and the way to change that (PS-UX-031). */
export function usePhotoOnProfile(plantInstanceKey: string): PhotoOnProfile {
  const { t } = useTranslation();
  const notification = useNotification();
  const { choose: save, dialog } = useEventVisibility(plantInstanceKey);
  const [place, setPlace] = useState<PhotoPlace | null>(null);
  const [problemKey, setProblemKey] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const event = useRef<ProfileEvent | null>(null);
  const reported = useRef<{ found: ProfileEvent | null; release: boolean } | null>(null);
  /** The latest photo reported: an answer about an earlier one says nothing any more. */
  const latest = useRef(0);
  useEffect(
    () => () => {
      latest.current += 1;
    },
    [plantInstanceKey],
  );

  const change = useCallback(
    async (eventKey: string, choice: 'public' | 'internal') => {
      const asked = latest.current;
      setIsSaving(true);
      setProblemKey(null);
      const result = await save(eventKey, choice);
      if (asked !== latest.current) return;
      setIsSaving(false);
      switch (result.state) {
        case 'saved':
        case 'notSaved':
          setPlace(placeOf(result.event, true));
          if (result.state === 'notSaved') setProblemKey(`${TEXTS}.notSaved`);
          break;
        case 'conflict':
          setProblemKey(`${TEXTS}.conflict`);
          break;
        case 'gone':
          setPlace(null);
          notification.error(t('pages.plantTimeline.visibility.gone'));
          break;
        case 'refused':
          setProblemKey(profileErrorKey(result.error));
          break;
        default:
          setProblemKey(`${TEXTS}.${result.state === 'unknown' ? 'noAnswer' : 'textsFirst'}`);
      }
    },
    [notification, save, t],
  );

  const locate = useCallback(
    async (found: ProfileEvent | null, release: boolean) => {
      const asked = latest.current;
      // Also a plant without a profile has a history, and then there is nothing to say.
      let isProfileSeen: boolean;
      let isResting: boolean;
      try {
        const identity = await getPlantIdentity(plantInstanceKey);
        isProfileSeen = identity.effective_visibility !== 'internal';
        isResting = identity.status !== 'active';
      } catch (error) {
        const isGone = isProfileMissing(error);
        if (!isGone) captureHandledError(error, { source: 'usePhotoOnProfile' });
        if (asked !== latest.current) return;
        if (!isGone) setPlace('unchecked');
        else setPlace(release ? 'gone' : null);
        return;
      }
      if (asked !== latest.current) return;
      const next = found === null ? 'unknown' : placeOf(found, isProfileSeen);
      setPlace(isResting && next !== 'date' ? 'resting' : next);
      if (release && found !== null && next === 'hidden' && !isResting)
        await change(found.event_key, 'public');
    },
    [change, plantInstanceKey],
  );

  const report = useCallback(
    async (photo: UploadedPlantPhoto, { release } = { release: false }) => {
      latest.current += 1;
      const found = photo.profile_event;
      event.current = found;
      reported.current = { found, release };
      setProblemKey(null);
      setIsSaving(false);
      if (found?.effective_visibility === 'public') {
        setPlace('shown');
        return;
      }
      setPlace(null);
      await locate(found, release);
    },
    [locate],
  );
  const retry = useCallback(async () => {
    if (reported.current === null) return;
    const asked = latest.current;
    setIsSaving(true);
    await locate(reported.current.found, reported.current.release);
    if (asked === latest.current) setIsSaving(false);
  }, [locate]);

  const choose = useCallback(
    async (choice: 'public' | 'internal') => {
      if (event.current) await change(event.current.event_key, choice);
    },
    [change],
  );
  const dismiss = useCallback(() => setPlace(null), []);

  return useMemo(
    () => ({ place, problemKey, isSaving, report, choose, retry, dismiss, dialog }),
    [place, problemKey, isSaving, report, choose, retry, dismiss, dialog],
  );
}
