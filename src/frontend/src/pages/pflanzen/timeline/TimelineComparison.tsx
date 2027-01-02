import { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import { getPlantBeforeAfter } from '@/api/endpoints/plantIdentity';
import MemberComparison from '../profile/MemberComparison';
import { useProfilePart } from '../profile/useProfilePart';

interface TimelineComparisonProps {
  plantInstanceKey: string;
  /** Reads it again after somebody chose who sees an entry. */
  version: string;
}

/**
 * PS-UX-018 (F-45) — the oldest and the newest photo of the profile above the history. Nothing without two of them,
 * and nothing when they cannot be read: nobody came here for it.
 */
export default function TimelineComparison({ plantInstanceKey, version }: TimelineComparisonProps) {
  const { t } = useTranslation();
  const read = useCallback(
    (signal: AbortSignal) => getPlantBeforeAfter(plantInstanceKey, signal),
    [plantInstanceKey],
  );
  const { data: pair } = useProfilePart(read, { version });
  if (!pair) return null;
  return (
    <Box
      component="section"
      aria-labelledby="timeline-comparison-title"
      sx={{ mb: 3 }}
      data-testid="identity-before-after"
    >
      <Typography
        id="timeline-comparison-title"
        component="h3"
        variant="subtitle1"
        sx={{ fontWeight: 600 }}
      >
        {t('pages.publicProfile.extras.comparison.title')}
      </Typography>
      <Typography variant="body2" color="text.secondary">
        {t('pages.plantIdentity.extras.comparison.intro')}
      </Typography>
      <MemberComparison pair={pair} />
    </Box>
  );
}
