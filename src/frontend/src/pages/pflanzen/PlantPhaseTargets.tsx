import { useEffect, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import EmptyState from '@/components/common/EmptyState';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import { errorKey } from '@/api/errors';
import * as phasesApi from '@/api/endpoints/phases';
import type { PhaseTargets } from '@/api/types';
import { useRetryFocus } from '@/hooks/useRetryFocus';
import { captureHandledError } from '@/observability/errorTracking';
import ProfileCards from './ProfileCards';

interface Props {
  plantKey: string;
  /** The plant's current phase key; only a change of it reloads the targets. */
  phaseKey: string;
  speciesKey: string;
}

/**
 * The catalogue's climate and nutrient targets for the phase a plant stands in, read-only (#3477).
 *
 * Asked by plant, not by phase key: on a phase sequence that key names no growth phase.
 */
export default function PlantPhaseTargets({ plantKey, phaseKey, speciesKey }: Props) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [targets, setTargets] = useState<PhaseTargets | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  // A retry runs through the effect as well, so switching the plant drops its late answer.
  const [attempt, setAttempt] = useState(0);
  const headingId = useId();
  const status = loadError ? 'failed' : targets ? 'ready' : 'loading';
  const { attachRegion, beginRetry, failureId } = useRetryFocus(status, headingId);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setTargets(null);
      setLoadError(null);
      try {
        const loaded = await phasesApi.getCurrentPhaseTargets(plantKey);
        if (!cancelled) setTargets(loaded);
      } catch (err) {
        if (cancelled) return;
        captureHandledError(err, { source: 'PlantPhaseTargets' });
        setLoadError(errorKey(err, 'errors.loadFailed'));
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [plantKey, phaseKey, attempt]);

  const retry = () => {
    beginRetry();
    setAttempt((n) => n + 1);
  };

  const { phase, requirement_profile: climate = null, nutrient_profile: nutrients = null } = targets ?? {};

  return (
    <Box ref={attachRegion}>
      {loadError && <ErrorDisplay error={loadError} onRetry={retry} retryButtonId={failureId} />}
      {status === 'loading' && <LoadingSkeleton variant="card" />}
      {status === 'ready' && (
        <Box sx={{ mt: 3 }} data-testid="plant-phase-targets">
          <Typography variant="h6" id={headingId} tabIndex={-1} sx={{ mb: 2 }}>
            {phase
              ? t('pages.profiles.phaseHeading', { phase: t(`enums.phaseName.${phase}`, { defaultValue: phase }) })
              : t('pages.profiles.currentPhaseHeading')}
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
            <EmptyState
              message={t('pages.profiles.noCatalogueValue')}
              actionLabel={speciesKey ? t('pages.plantInstances.viewSpecies') : undefined}
              onAction={speciesKey ? () => navigate(`/stammdaten/species/${speciesKey}`) : undefined}
            />
          )}
        </Box>
      )}
    </Box>
  );
}
