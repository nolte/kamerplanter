import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Link from '@mui/material/Link';
import Typography from '@mui/material/Typography';
import { visuallyHidden } from '@mui/utils';
import type { PublicPlant } from '@/api/types';
import PhotoComparison from '@/components/plantProfile/PhotoComparison';
import { yearReviewText } from '@/components/plantProfile/yearReviewText';

const EXTRAS = 'pages.publicProfile.extras';

/** F-45 — the year in numbers and two photos side by side, where the garden switched them on. A chunk of its own. */
export default function PublicExtras({ plant }: { plant: PublicPlant }) {
  const { t } = useTranslation();
  const reviewId = useId();
  const comparisonId = useId();
  const { year_review: review, before_after: pair } = plant;
  return (
    <>
      {review && (
        <Box
          component="section"
          aria-labelledby={reviewId}
          sx={{ mt: 3 }}
          data-testid="public-year-review"
        >
          <Typography id={reviewId} variant="h6" component="h2">
            {t(`${EXTRAS}.yearReview.title`)}
          </Typography>
          <Typography sx={{ overflowWrap: 'anywhere' }}>
            {yearReviewText(t, plant.profile.display_name, review)}
          </Typography>
        </Box>
      )}
      {pair && (
        <Box
          component="section"
          aria-labelledby={comparisonId}
          sx={{ mt: 3 }}
          data-testid="public-before-after"
        >
          <Typography id={comparisonId} variant="h6" component="h2">
            {t(`${EXTRAS}.comparison.title`)}
          </Typography>
          <PhotoComparison
            pair={pair}
            photoOf={(photo) => (
              <Link
                href={photo.url}
                target="_blank"
                rel="noopener noreferrer"
                sx={{ display: 'block', minHeight: 48 }}
              >
                <Box
                  component="img"
                  src={photo.thumbnail_url}
                  srcSet={`${photo.thumbnail_url} 512w, ${photo.url} 1280w`}
                  sizes="(min-width: 600px) 240px, 50vw"
                  alt={photo.alt_text}
                  lang={plant.language}
                  loading="lazy"
                  sx={{
                    display: 'block',
                    width: '100%',
                    aspectRatio: '3 / 4',
                    objectFit: 'cover',
                    borderRadius: 1,
                    bgcolor: 'action.hover',
                  }}
                />
                <Box component="span" sx={visuallyHidden}>
                  {t('pages.publicProfile.events.enlarge')}
                </Box>
              </Link>
            )}
          />
        </Box>
      )}
    </>
  );
}
