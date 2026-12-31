import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Typography from '@mui/material/Typography';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import { changePhaseTargets, listOwnPhaseTargets } from '@/api/endpoints/phaseTargets';
import { errorKey } from '@/api/errors';
import type { GardenPhaseTargets, GardenPhaseTargetsUpdate } from '@/api/types';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import { useApiError } from '@/hooks/useApiError';
import { useNotification } from '@/hooks/useNotification';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { captureHandledError } from '@/observability/errorTracking';
import { formatNumberWithUnit } from '@/utils/formatting';
import { TARGET_FIELDS } from './targetFields';

/** Resets every target; the server then removes the record. */
const NOTHING: GardenPhaseTargetsUpdate = {
  ...Object.fromEntries(TARGET_FIELDS.map(({ name }) => [name, null])),
  no_vpd_target: null,
};

/**
 * The garden's own targets for phases the species no longer has, e.g. after a rename (REQ-003 §3a, #3460).
 *
 * They have no effect. Nothing is shown when there are none; only after a removal here the section stays, so the focus
 * has a heading to go to when the button is gone.
 */
export default function OrphanedTargetsSection({ speciesKey }: { speciesKey: string }) {
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const { canEdit, hasTenant } = useTenantPermissions();
  const [orphans, setOrphans] = useState<GardenPhaseTargets[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [asked, setAsked] = useState<GardenPhaseTargets | null>(null);
  const [removing, setRemoving] = useState(false);
  const [removedHere, setRemovedHere] = useState(false);
  const headingRef = useRef<HTMLHeadingElement | null>(null);
  const focusHeading = useRef(false);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const own = await listOwnPhaseTargets(speciesKey);
        if (cancelled) return;
        setOrphans(own.filter((targets) => !targets.phase_exists));
        setLoadError(null);
      } catch (err) {
        if (cancelled) return;
        captureHandledError(err, { source: 'OrphanedTargetsSection' });
        setLoadError(errorKey(err, 'errors.loadFailed'));
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [speciesKey, attempt]);

  const removeAsked = async () => {
    if (!asked) return;
    setRemoving(true);
    try {
      await changePhaseTargets(speciesKey, asked.phase_name, NOTHING);
      setOrphans((shown) => shown.filter((targets) => targets.phase_name !== asked.phase_name));
      setRemovedHere(true);
      focusHeading.current = true;
      notification.success(t('pages.gardenTargets.orphanRemoved'));
      setAsked(null);
    } catch (err) {
      handleError(err);
    } finally {
      setRemoving(false);
    }
  };

  if (loadError) return <ErrorDisplay error={loadError} onRetry={() => setAttempt((n) => n + 1)} />;
  if (orphans.length === 0 && !removedHere) return null;

  const phaseLabel = (targets: GardenPhaseTargets) =>
    t(`enums.phaseName.${targets.phase_name}`, { defaultValue: targets.phase_name });

  return (
    <Box component="section" sx={{ mt: 4 }} data-testid="orphaned-targets">
      <Typography variant="h6" component="h2" ref={headingRef} tabIndex={-1}>
        {t('pages.gardenTargets.orphanTitle')}
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {t(orphans.length > 0 ? 'pages.gardenTargets.orphanIntro' : 'pages.gardenTargets.orphanNone')}
      </Typography>
      {orphans.map((targets) => (
        <Card key={targets.phase_name} variant="outlined" sx={{ mb: 1 }} data-testid={`orphaned-targets-row-${targets.phase_name}`}>
          <CardContent sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, justifyContent: 'space-between', alignItems: 'center' }}>
            <Box>
              <Typography variant="subtitle2" component="h3">
                {phaseLabel(targets)}
              </Typography>
              {TARGET_FIELDS.filter(({ name }) => targets.targets[name].source === 'garden').map(({ name, labelKey, unit }) => {
                const { value } = targets.targets[name];
                const shown = value === null ? t('pages.gardenTargets.noVpdTarget') : formatNumberWithUnit(value, unit);
                return (
                  <Typography key={name} variant="body2" color="text.secondary">
                    {t(labelKey)}: {shown}
                  </Typography>
                );
              })}
            </Box>
            {(!hasTenant || canEdit) && (
              <Button
                startIcon={<RestartAltIcon />}
                sx={{ minHeight: 48 }}
                onClick={() => setAsked(targets)}
                aria-label={t('pages.gardenTargets.orphanRemoveNamed', { phase: phaseLabel(targets) })}
                data-testid={`remove-orphaned-targets-${targets.phase_name}`}
              >
                {t('pages.gardenTargets.orphanRemove')}
              </Button>
            )}
          </CardContent>
        </Card>
      ))}
      <ConfirmDialog
        open={asked !== null}
        title={t('pages.gardenTargets.orphanRemove')}
        message={t('pages.gardenTargets.orphanConfirm', { phase: asked ? phaseLabel(asked) : '' })}
        confirmLabel={t('pages.gardenTargets.orphanRemove')}
        destructive
        loading={removing}
        onConfirm={() => void removeAsked()}
        onCancel={() => setAsked(null)}
        onExited={() => {
          if (focusHeading.current) headingRef.current?.focus();
          focusHeading.current = false;
        }}
      />
    </Box>
  );
}
