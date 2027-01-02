import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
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
import { CHANGED_MEANWHILE, LOOKED_UP, readAgain, type ProfileNotice } from './profileNotice';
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
  | { state: 'profile'; identity: PlantIdentity; wish: LinkWish | null };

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
  const [notice, setNotice] = useState<ProfileNotice | null>(null);
  // Something the person did replaced what they were on: the new heading takes the focus. Opening the tab does not.
  const [movesFocus, setMovesFocus] = useState(false);

  /**
   * `because`: i18n key of why it is read again; shown next to what was found. `hasFocus`: somebody pressed something
   * that is gone then.
   */
  const load = useCallback(
    async (because?: string, hasFocus = because !== undefined) => {
      const ticket = beginLoad();
      setShown({ state: 'loading' });
      setNotice(null);
      setMovesFocus(hasFocus);
      const say = (savedLevel?: PlantIdentity['visibility']) =>
        setNotice(because ? { textKey: because, savedLevel } : null);
      try {
        const identity = await getPlantIdentity(plantInstanceKey, ticket.signal);
        if (!ticket.isCurrent()) return;
        setShown({ state: 'profile', identity, wish: null });
        say(identity.visibility);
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
        if (!ticket.isCurrent()) return;
        setShown({ state: 'empty', start });
        say();
      } catch (error) {
        if (ticket.isCurrent())
          setShown({ state: 'failed', error: errorKey(error, 'errors.loadFailed') });
      }
    },
    [beginLoad, plantInstanceKey],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const outdated = () => void load(CHANGED_MEANWHILE);
  /** The profile stays on the page while it is read again. */
  const uncertain = async (wasAboutLink = false) => {
    const found = await readAgain(plantInstanceKey, wasAboutLink);
    const identity = found.identity;
    if (identity) setShown({ state: 'profile', identity, wish: null });
    setNotice(found.notice);
  };

  return (
    <Box data-testid="plant-identity-tab">
      <Box role="status">
        {notice && (
          <Alert
            severity="warning"
            onClose={notice.isUnknown ? undefined : () => setNotice(null)}
            action={
              notice.canLookAgain && (
                <Button
                  color="inherit"
                  onClick={() => void load(LOOKED_UP)}
                  sx={{ minHeight: 44 }}
                  data-testid="identity-look-again"
                >
                  {t('pages.plantIdentity.notice.lookAgain')}
                </Button>
              )
            }
            sx={{
              maxWidth: 640,
              mb: 3,
              flexWrap: 'wrap',
              '& .MuiAlert-message': { flex: '1 1 200px' },
            }}
            data-testid="identity-notice"
          >
            {t(notice.textKey)}{' '}
            {notice.savedLevel &&
              t('pages.plantIdentity.notice.savedLevel', {
                level: t(`enums.identityVisibility.${notice.savedLevel}`),
              })}
            {notice.wasAboutLink && ` ${t('pages.plantIdentity.notice.oldLink')}`}
          </Alert>
        )}
      </Box>
      {shown.state === 'loading' && (
        <Box role="status" aria-label={t('pages.plantIdentity.loading')}>
          <LoadingSkeleton variant="card" />
        </Box>
      )}
      {shown.state === 'failed' && (
        <ErrorDisplay error={shown.error} onRetry={() => void load(undefined, true)} />
      )}
      {shown.state === 'empty' && (
        <ProfileEmptyState
          start={shown.start}
          canCreate={canEdit && !removed}
          removed={removed}
          movesFocus={movesFocus}
          onCreate={() => {
            setNotice(null);
            setShown({ state: 'creating', start: shown.start });
          }}
        />
      )}
      {shown.state === 'creating' && (
        <ProfileWizard
          plantInstanceKey={plantInstanceKey}
          start={shown.start}
          onCancel={() => {
            setMovesFocus(true);
            setShown({ state: 'empty', start: shown.start });
          }}
          onDone={({ notice: said, ...result }) => {
            setMovesFocus(true);
            setNotice(said);
            setShown({ state: 'profile', ...result });
          }}
          onOutdated={outdated}
        />
      )}
      {shown.state === 'profile' && (
        <ProfileCard
          identity={shown.identity}
          plantRemoved={removed}
          movesFocus={movesFocus}
          wish={shown.wish}
          isLevelUnknown={notice?.isUnknown === true}
          onWishDone={() => setShown({ ...shown, wish: null })}
          onChanged={(identity) => {
            setNotice(null);
            setShown({ ...shown, identity });
          }}
          onDeleted={() => void load(undefined, true)}
          onOutdated={outdated}
          onUncertain={uncertain}
        />
      )}
    </Box>
  );
}
