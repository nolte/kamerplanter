import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import { errorKey } from '@/api/errors';
import { getPlantIdentity, getPlantIdentityStart } from '@/api/endpoints/plantIdentity';
import type { PlantIdentity, PlantIdentityStart } from '@/api/types';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import ProfileCard from './ProfileCard';
import ProfileEmptyState from './ProfileEmptyState';
import { isProfileMissing } from './profileErrors';
import type { LinkWish } from './ProfileLink';
import ProfileWizard from './ProfileWizard';

interface PlantIdentityTabProps {
  plantInstanceKey: string;
  /** The plant left the garden. */
  removed?: boolean;
}

type Shown =
  | { state: 'loading' }
  | { state: 'failed'; error: string }
  | { state: 'empty'; start: PlantIdentityStart }
  | { state: 'creating'; start: PlantIdentityStart }
  | {
      state: 'profile';
      identity: PlantIdentity;
      wish: LinkWish | null;
      problem: string | null;
    };

/**
 * REQ-055 §25.2, §25.3 (F-43) — the tab "Profil": from nothing to a link in three steps, and the profile afterwards.
 *
 * It asks no module setting: a profile belongs to the plant, for every level of experience and in both modes (PS-UX-001).
 */
export default function PlantIdentityTab({
  plantInstanceKey,
  removed = false,
}: PlantIdentityTabProps) {
  const { t } = useTranslation();
  const { canEdit } = useTenantPermissions();
  const beginLoad = useAbortableLoad();
  const [shown, setShown] = useState<Shown>({ state: 'loading' });

  const load = useCallback(async () => {
    const ticket = beginLoad();
    setShown({ state: 'loading' });
    try {
      const identity = await getPlantIdentity(plantInstanceKey, ticket.signal);
      if (ticket.isCurrent()) setShown({ state: 'profile', identity, wish: null, problem: null });
      return;
    } catch (error) {
      if (!ticket.isCurrent()) return;
      if (!isProfileMissing(error)) {
        setShown({ state: 'failed', error: errorKey(error, 'errors.loadFailed') });
        return;
      }
    }
    try {
      const start = await getPlantIdentityStart(plantInstanceKey, ticket.signal);
      if (ticket.isCurrent()) setShown({ state: 'empty', start });
    } catch (error) {
      if (ticket.isCurrent())
        setShown({ state: 'failed', error: errorKey(error, 'errors.loadFailed') });
    }
  }, [beginLoad, plantInstanceKey]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <Box data-testid="plant-identity-tab">
      {shown.state === 'loading' && (
        <Box role="status" aria-label={t('pages.plantIdentity.loading')}>
          <LoadingSkeleton variant="card" />
        </Box>
      )}
      {shown.state === 'failed' && <ErrorDisplay error={shown.error} onRetry={load} />}
      {shown.state === 'empty' && (
        <ProfileEmptyState
          start={shown.start}
          canCreate={canEdit && !removed}
          removed={removed}
          onCreate={() => setShown({ state: 'creating', start: shown.start })}
        />
      )}
      {shown.state === 'creating' && (
        <ProfileWizard
          plantInstanceKey={plantInstanceKey}
          start={shown.start}
          onCancel={() => setShown({ state: 'empty', start: shown.start })}
          onDone={(result) => setShown({ state: 'profile', ...result })}
        />
      )}
      {shown.state === 'profile' && (
        <ProfileCard
          identity={shown.identity}
          plantRemoved={removed}
          wish={shown.wish}
          problem={shown.problem}
          onWishDone={() => setShown({ ...shown, wish: null })}
          onChanged={(identity) => setShown({ ...shown, identity, problem: null })}
          onDeleted={load}
          onOutdated={load}
        />
      )}
    </Box>
  );
}
