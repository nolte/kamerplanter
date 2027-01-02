import { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import { previewPlantIdentityEvents } from '@/api/endpoints/plantIdentity';
import type { IdentityVisibility } from '@/api/types';
import AuthImage from '@/components/common/AuthImage';
import PlantEventList from '@/components/plantProfile/PlantEventList';
import { useEventPages } from '@/components/plantProfile/useEventPages';

interface PreviewEventsProps {
  plantInstanceKey: string;
  visibility: IdentityVisibility;
  language: string;
  /** Loads them again after a change that may concern them. */
  version: string;
}

/** The events others see at `visibility`, as the server projects them; nothing is worked out here. */
export default function PreviewEvents({
  plantInstanceKey,
  visibility,
  language,
  version,
}: PreviewEventsProps) {
  const { t } = useTranslation();
  const loadPage = useCallback(
    (cursor: string | undefined, signal: AbortSignal) =>
      previewPlantIdentityEvents(plantInstanceKey, visibility, cursor, signal),
    [plantInstanceKey, visibility],
  );
  const pages = useEventPages(loadPage, version);

  return (
    <PlantEventList
      pages={pages}
      eventOf={(item) => item.event}
      photosOf={({ event, member_photo_urls }) =>
        member_photo_urls.map((uri, number) => (
          <Box key={uri} sx={{ aspectRatio: '4 / 3', borderRadius: 1, overflow: 'hidden' }}>
            <AuthImage uri={uri} alt={event.photos[number]?.alt_text ?? ''} />
          </Box>
        ))
      }
      language={language}
      heading="h4"
      empty={t('pages.plantIdentity.preview.noEvents')}
    />
  );
}
