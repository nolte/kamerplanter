import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Link from '@mui/material/Link';
import { visuallyHidden } from '@mui/utils';
import { getPublicPlantEvents } from '@/api/endpoints/publicPlants';
import type { PublicPlantEvent } from '@/api/types';
import PlantEventList from '@/components/plantProfile/PlantEventList';
import { needsEnumTexts } from '@/components/plantProfile/publicEventDetails';
import { useEventPages } from '@/components/plantProfile/useEventPages';
import { loadEnumTexts } from '@/i18n';

/** F-44 — what the garden shows of the plant's history. A chunk of its own: the page is there before it. */
export default function PublicEvents({ address, language }: { address: string; language: string }) {
  const { t, i18n } = useTranslation();
  const loadPage = useCallback(
    (cursor: string | undefined, signal: AbortSignal) =>
      getPublicPlantEvents(address, cursor, signal),
    [address],
  );
  const pages = useEventPages(loadPage);

  const needsTexts = needsEnumTexts(pages.items ?? []);
  const [, setTextsLoaded] = useState(false);
  useEffect(() => {
    if (!needsTexts) return;
    // Without them the events say a little less; nothing else is missing.
    loadEnumTexts(i18n.language).then(
      () => setTextsLoaded(true),
      () => undefined,
    );
  }, [needsTexts, i18n.language]);

  return (
    <PlantEventList
      pages={pages}
      eventOf={(event) => event}
      photosOf={photosOf(t('pages.publicProfile.events.enlarge'))}
      language={language}
      heading="h2"
      empty={t('pages.publicProfile.events.empty')}
    />
  );
}

const photosOf = (enlarge: string) => (event: PublicPlantEvent) =>
  event.photos.map((photo) => (
    <Link
      key={photo.url}
      href={photo.url}
      target="_blank"
      rel="noopener noreferrer"
      sx={{ display: 'block', minHeight: 48 }}
    >
      <Box
        component="img"
        src={photo.thumbnail_url}
        srcSet={`${photo.thumbnail_url} 512w, ${photo.url} 1280w`}
        sizes={`(min-width: 600px) ${event.photos.length > 1 ? 270 : 552}px, ${event.photos.length > 1 ? 50 : 100}vw`}
        alt={photo.alt_text}
        loading="lazy"
        sx={{
          display: 'block',
          width: '100%',
          aspectRatio: '4 / 3',
          objectFit: 'cover',
          borderRadius: 1,
          bgcolor: 'action.hover',
        }}
      />
      <Box component="span" sx={visuallyHidden}>
        {enlarge}
      </Box>
    </Link>
  ));
