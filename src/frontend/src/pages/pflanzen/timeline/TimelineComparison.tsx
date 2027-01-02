import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import type { PhotoPair } from '@/api/types';
import MemberComparison from '../profile/MemberComparison';

/** PS-UX-018 (F-45) — the oldest and the newest photo of the profile above the history. */
export default function TimelineComparison({ pair }: { pair: PhotoPair }) {
  const { t } = useTranslation();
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
