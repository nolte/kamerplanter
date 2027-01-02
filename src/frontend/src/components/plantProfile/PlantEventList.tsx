import { useEffect, useId, useRef, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Typography from '@mui/material/Typography';
import type { PublicPlantEvent } from '@/api/types';
import { partialDate } from './partialDate';
import { publicEventDetails } from './publicEventDetails';
import type { EventPages } from './useEventPages';

interface PlantEventListProps<T> {
  pages: EventPages<T>;
  eventOf: (item: T) => PublicPlantEvent;
  /** One element for each photo of the event. */
  photosOf: (item: T) => ReactNode[];
  /** The language the garden wrote in. */
  language: string;
  heading: 'h2' | 'h4';
  /** What to say when there is none. */
  empty: ReactNode;
}

/**
 * The events of a plant profile as everybody sees them: the public page (F-44) and its preview in the garden. What is
 * shown is decided by the server alone. A failure says only that the events are missing, never that there are none.
 */
export default function PlantEventList<T>({
  pages,
  eventOf,
  photosOf,
  language,
  heading,
  empty,
}: PlantEventListProps<T>) {
  const { t } = useTranslation();
  const titleId = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const endRef = useRef<HTMLParagraphElement>(null);
  const { items, hasMore, isLoadingMore, isLoadingFirst, failed } = pages;

  // The button somebody pressed is gone with its answer: the keyboard goes on where the events are.
  const pressed = useRef<'retry' | 'more' | null>(null);
  useEffect(() => {
    if (pressed.current === null || isLoadingMore || failed !== null || items === null) return;
    const target = pressed.current === 'retry' ? headingRef.current : endRef.current;
    pressed.current = null;
    if (document.activeElement === document.body) target?.focus();
  }, [items, isLoadingMore, failed]);

  return (
    <Box component="section" aria-labelledby={titleId} sx={{ mt: 3 }} data-testid="public-events">
      <Typography
        ref={headingRef}
        tabIndex={-1}
        id={titleId}
        variant="h6"
        component={heading}
        sx={{ outline: 'none' }}
      >
        {t('pages.publicProfile.events.title')}
      </Typography>
      {items !== null && items.length > 0 && (
        <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
          {items.map((item) => {
            const event = eventOf(item);
            return (
              <EventEntry
                key={event.id}
                event={event}
                language={language}
                photos={photosOf(item)}
              />
            );
          })}
        </Box>
      )}
      <Box role="status">
        {items === null && failed === null && (
          <Typography variant="body2" color="text.secondary" sx={{ py: 1 }}>
            {t('pages.publicProfile.events.loading')}
          </Typography>
        )}
        {items?.length === 0 && (
          <Typography
            component="div"
            variant="body2"
            color="text.secondary"
            sx={{ py: 1 }}
            data-testid="public-events-empty"
          >
            {empty}
          </Typography>
        )}
        {failed && (
          <Alert severity="warning" sx={{ mt: 1 }} data-testid="public-events-failed">
            {t(`pages.publicProfile.events.${failed === 'first' ? 'failed' : 'failedMore'}`)}
          </Alert>
        )}
      </Box>
      {(failed === 'first' || hasMore) && (
        <Button
          onClick={() => {
            if (isLoadingFirst) return;
            pressed.current = failed === 'first' ? 'retry' : 'more';
            if (failed === 'first') pages.retry();
            else pages.loadMore();
          }}
          // Not `disabled`: that would take the focus away from the button.
          aria-disabled={isLoadingMore || isLoadingFirst}
          aria-busy={isLoadingMore}
          startIcon={
            isLoadingMore ? <CircularProgress size={16} color="inherit" aria-hidden /> : undefined
          }
          sx={{ mt: 1, minHeight: 48 }}
          data-testid="public-events-more"
        >
          {t(failed ? 'common.retry' : 'pages.publicProfile.events.more')}
        </Button>
      )}
      {items !== null && items.length > 0 && !hasMore && (
        <Typography
          ref={endRef}
          tabIndex={-1}
          variant="body2"
          color="text.secondary"
          sx={{ mt: 1, outline: 'none' }}
          data-testid="public-events-end"
        >
          {t('pages.publicProfile.events.end')}
        </Typography>
      )}
    </Box>
  );
}

function EventEntry({
  event,
  language,
  photos,
}: {
  event: PublicPlantEvent;
  language: string;
  photos: ReactNode[];
}) {
  const { t, i18n } = useTranslation();
  const details = publicEventDetails({ t, i18n }, event);
  return (
    <Box
      component="li"
      sx={{ py: 1.5, borderBottom: 1, borderColor: 'divider' }}
      data-testid={`public-event-${event.id}`}
    >
      <Typography lang={language} sx={{ fontWeight: 500, overflowWrap: 'anywhere' }}>
        {event.text}
      </Typography>
      <Typography variant="body2" color="text.secondary">
        <time dateTime={event.occurred_on}>{partialDate(event.occurred_on)}</time>
        {event.is_automatic && ` · ${t('pages.publicProfile.events.automatic')}`}
      </Typography>
      {event.title && (
        <Typography lang={language} sx={{ mt: 0.5, overflowWrap: 'anywhere' }}>
          {event.title}
        </Typography>
      )}
      {details.length > 0 && (
        <Typography variant="body2" sx={{ mt: 0.5, overflowWrap: 'anywhere' }}>
          {details.join(' · ')}
        </Typography>
      )}
      {photos.length > 0 && (
        <Box
          sx={{
            display: 'grid',
            gap: 1,
            mt: 1,
            gridTemplateColumns: photos.length > 1 ? '1fr 1fr' : '1fr',
          }}
        >
          {photos}
        </Box>
      )}
      {event.caption && (
        <Typography
          variant="body2"
          lang={language}
          sx={{ mt: 0.5, whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}
        >
          {event.caption}
        </Typography>
      )}
    </Box>
  );
}
