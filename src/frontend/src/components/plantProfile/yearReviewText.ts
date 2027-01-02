import type { TFunction } from 'i18next';
import type { PlantYearReview } from '@/api/types';

const EXTRAS = 'pages.publicProfile.extras.yearReview';

/** „Mona wurde 2026 14× gegossen, hat 2 neue Blätter bekommen und 5 Fotos gesammelt.“ — without what did not happen. */
export function yearReviewText(t: TFunction, name: string, review: PlantYearReview): string {
  const { year, watering_count, new_leaf_count, photo_count } = review;
  const parts = [
    watering_count > 0 && 'watered',
    new_leaf_count > 0 && 'leaves',
    photo_count > 0 && 'photos',
  ].filter(Boolean);
  return t(`${EXTRAS}.sentence.${parts.join('_')}`, {
    name,
    year: String(year),
    waterings: watering_count,
    leaves: t(`${EXTRAS}.leaves`, { count: new_leaf_count }),
    photos: t(`${EXTRAS}.photos`, { count: photo_count }),
  });
}
