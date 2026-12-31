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
import type { GardenPhaseTargets, PhaseTargets } from '@/api/types';
import { useRetryFocus } from '@/hooks/useRetryFocus';
import { captureHandledError } from '@/observability/errorTracking';
import GardenTargetsCard from './phaseTargets/GardenTargetsCard';
import ProfileCards from './ProfileCards';

interface Props {
  plantKey: string;
  /** The plant's current phase key; only a change of it reloads the targets. */
  phaseKey: string;
  speciesKey: string;
  /** Name of the species, to say whose plants a change reaches. */
  speciesName: string;
}

/**
 * The climate and nutrient targets for the phase a plant stands in (#3477). The climate and light targets carry the
 * garden's own values and can be changed here for the garden (REQ-003 §3a, #3460); the catalogue cannot.
 *
 * Asked by plant, not by phase key: on a phase sequence that key names no growth phase.
 */
export default function PlantPhaseTargets({ plantKey, phaseKey, speciesKey, speciesName }: Props) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [targets, setTargets] = useState<PhaseTargets | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  // A retry runs through the effect as well, so switching the plant drops its late answer.
  const [attempt, setAttempt] = useState(0);
  // The answer to the last change, until the targets were read again.
  const [saved, setSaved] = useState<GardenPhaseTargets | null>(null);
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

  // The answer to a change is about the phase name, not about this plant, and leaves the profile beside it out. So
  // the targets are read again, with the page staying as it is; if that fails, the saved values remain in sight.
  useEffect(() => {
    if (!saved) return;
    let cancelled = false;
    const refresh = async () => {
      try {
        const loaded = await phasesApi.getCurrentPhaseTargets(plantKey);
        if (!cancelled) setTargets(loaded);
      } catch (err) {
        if (!cancelled) captureHandledError(err, { source: 'PlantPhaseTargets' });
      }
      if (!cancelled) setSaved(null);
    };
    void refresh();
    return () => {
      cancelled = true;
    };
  }, [saved, plantKey, phaseKey]);

  const retry = () => {
    beginRetry();
    setAttempt((n) => n + 1);
  };

  const { phase, climate = null, requirement_profile: catalogue, nutrient_profile: nutrients = null } = targets ?? {};
  const phaseLabel = phase ? t(`enums.phaseName.${phase}`, { defaultValue: phase }) : '';
  const nothingKnown = !climate?.has_catalogue_profile && !climate?.has_own_values && !catalogue && !nutrients;
  const showChanged = (changed: GardenPhaseTargets) => {
    // Without the old profile: it states the origin of the light hours from before the change.
    setTargets((shown) => (shown ? { ...shown, climate: changed, requirement_profile: null } : shown));
    setSaved(changed);
  };

  return (
    <Box ref={attachRegion}>
      {loadError && <ErrorDisplay error={loadError} onRetry={retry} retryButtonId={failureId} />}
      {status === 'loading' && <LoadingSkeleton variant="card" />}
      {status === 'ready' && (
        <Box sx={{ mt: 3 }} data-testid="plant-phase-targets">
          <Typography variant="h6" id={headingId} tabIndex={-1} sx={{ mb: 2 }}>
            {phase
              ? t('pages.profiles.phaseHeading', { phase: phaseLabel })
              : t('pages.profiles.currentPhaseHeading')}
          </Typography>
          {nothingKnown && (
            <EmptyState
              message={t('pages.profiles.noCatalogueValue')}
              actionLabel={speciesKey ? t('pages.plantInstances.viewSpecies') : undefined}
              onAction={speciesKey ? () => navigate(`/stammdaten/species/${speciesKey}`) : undefined}
            />
          )}
          <ProfileCards
            // An answer without the garden's targets still shows the profile.
            reqProfile={climate ? null : (catalogue ?? null)}
            readOnly
            nutProfile={nutrients}
            climateCard={
              climate ? (
                <GardenTargetsCard
                  climate={climate}
                  speciesName={speciesName}
                  phaseLabel={phaseLabel}
                  photoperiodSource={catalogue ? (catalogue.photoperiod_source ?? null) : undefined}
                  onChanged={showChanged}
                />
              ) : undefined
            }
          />
          {!nothingKnown && !nutrients && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              {t('pages.profiles.noCatalogueNutrients')}
            </Typography>
          )}
        </Box>
      )}
    </Box>
  );
}
