import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import EmptyState from '@/components/common/EmptyState';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import { errorKey } from '@/api/errors';
import * as phasesApi from '@/api/endpoints/phases';
import type { PhaseTargets } from '@/api/types';
import { captureHandledError } from '@/observability/errorTracking';
import ProfileCards from './ProfileCards';

interface Props {
  plantKey: string;
  /** The plant's current phase key; only a change of it reloads the targets. */
  phaseKey: string;
  phaseName: string;
}

/**
 * The catalogue's climate and nutrient targets for the phase a plant stands in, read-only (#3477).
 *
 * Asked by plant, not by phase key: on a phase sequence that key names no growth phase.
 */
export default function PlantPhaseTargets({ plantKey, phaseKey, phaseName }: Props) {
  const { t } = useTranslation();
  const [targets, setTargets] = useState<PhaseTargets | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const load = useCallback(
    async (isCancelled: () => boolean = () => false) => {
      setTargets(null);
      setLoadError(null);
      try {
        const loaded = await phasesApi.getCurrentPhaseTargets(plantKey);
        if (!isCancelled()) setTargets(loaded);
      } catch (err) {
        if (isCancelled()) return;
        captureHandledError(err, { source: 'PlantPhaseTargets' });
        setLoadError(errorKey(err, 'errors.loadFailed'));
      }
    },
    [plantKey],
  );

  useEffect(() => {
    let cancelled = false;
    void load(() => cancelled); // eslint-disable-line react-hooks/set-state-in-effect
    return () => {
      cancelled = true;
    };
  }, [load, phaseKey]);

  if (loadError) return <ErrorDisplay error={loadError} onRetry={() => void load()} />;
  if (!targets) return <LoadingSkeleton variant="card" />;

  const { requirement_profile: climate, nutrient_profile: nutrients } = targets;

  return (
    <Box sx={{ mt: 3 }} data-testid="plant-phase-targets">
      <Typography variant="h6" sx={{ mb: 2 }}>
        {t(`enums.phaseName.${phaseName}`, { defaultValue: phaseName })} — {t('entities.profile')}
      </Typography>
      {climate || nutrients ? (
        <>
          <ProfileCards reqProfile={climate} nutProfile={nutrients} readOnly />
          {!(climate && nutrients) && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              {t(climate ? 'pages.profiles.noCatalogueNutrients' : 'pages.profiles.noCatalogueClimate')}
            </Typography>
          )}
        </>
      ) : (
        <EmptyState message={t('pages.profiles.noCatalogueValue')} />
      )}
    </Box>
  );
}
