import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import { partialDate } from './partialDate';

const SIDES = ['before', 'after'] as const;

interface PhotoComparisonProps<T> {
  pair: Record<(typeof SIDES)[number], T>;
  /** One element for a photo; it brings its description. */
  photoOf: (photo: T) => ReactNode;
}

/** Two photos side by side, each with its day (PS-UX-018): nothing to drag or to hover over. */
export default function PhotoComparison<T extends { occurred_on: string }>({
  pair,
  photoOf,
}: PhotoComparisonProps<T>) {
  const { t } = useTranslation();
  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 1, mt: 1, maxWidth: 480 }}>
      {SIDES.map((side) => (
        <Box key={side} component="figure" sx={{ m: 0, minWidth: 0 }} data-testid={`photo-${side}`}>
          {photoOf(pair[side])}
          <Typography component="figcaption" variant="body2" sx={{ mt: 0.5 }}>
            <strong>{t(`pages.publicProfile.extras.comparison.${side}`)}</strong>
            <br />
            <time dateTime={pair[side].occurred_on}>{partialDate(pair[side].occurred_on)}</time>
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
