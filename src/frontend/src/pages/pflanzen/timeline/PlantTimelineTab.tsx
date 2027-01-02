import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Link from '@mui/material/Link';
import Typography from '@mui/material/Typography';
import { visuallyHidden } from '@mui/utils';
import EmojiEventsIcon from '@mui/icons-material/EmojiEvents';
import EmptyState from '@/components/common/EmptyState';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import { errorKey } from '@/api/errors';
import { getPlantBeforeAfter, getPlantIdentity } from '@/api/endpoints/plantIdentity';
import { listPlantTimeline } from '@/api/endpoints/plantTimeline';
import type { PlantIdentity, PlantTimelineEvent } from '@/api/types';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { useApiError } from '@/hooks/useApiError';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import DiaryEntryDialog from '../diary/DiaryEntryDialog';
import { isProfileMissing } from '../profile/profileErrors';
import { useProfilePart } from '../profile/useProfilePart';
import EventVisibilityDialog from './EventVisibilityDialog';
import TimelineBackfill from './TimelineBackfill';
import TimelineComparison from './TimelineComparison';
import TimelineFilters from './TimelineFilters';
import TimelineItem from './TimelineItem';
import { groupEvents } from './timelineEvents';
import { hasFilters, isRangeInvalid, NO_TIMELINE_FILTERS, timelineParams } from './timelineFilterState';

/** How long the history waits for the two photos above it; after that it goes without them. */
const COMPARISON_TIMEOUT_MS = 4000;

interface PlantTimelineTabProps {
  plantInstanceKey: string;
  /** The plant left the garden: nothing more to record. */
  readOnly?: boolean;
}

/**
 * REQ-055 §10 (F-27) — the "Verlauf" tab: everything that happened to a plant, newest first.
 *
 * What happened cannot be changed here. "Meilenstein festhalten" writes a diary entry, and the recorder makes the
 * event of it (PS-EVT-003); with a profile, each event has a choice of who may see it (PS-EVT-005, F-44). A plant older than the event index has gaps here, and the tab says so instead of looking complete
 * (PS-EVT-008).
 */
export default function PlantTimelineTab({ plantInstanceKey, readOnly = false }: PlantTimelineTabProps) {
  const { t } = useTranslation();
  const { handleError } = useApiError();
  const { canEdit } = useTenantPermissions();
  const canRecord = canEdit && !readOnly;
  const beginLoad = useAbortableLoad();

  const [events, setEvents] = useState<PlantTimelineEvent[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [filters, setFilters] = useState(NO_TIMELINE_FILTERS);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const endRef = useRef<HTMLParagraphElement>(null);

  // Who may see an event matters only once the plant has a profile; to those who read, the event says enough.
  const beginProfile = useAbortableLoad();
  const [profile, setProfile] = useState<PlantIdentity | 'none' | 'failed' | null>(null);
  const [choosing, setChoosing] = useState<{ event: PlantTimelineEvent; isDone: boolean } | null>(
    null,
  );
  const loadProfile = useCallback(async () => {
    if (!canEdit) return;
    const ticket = beginProfile();
    setProfile(null);
    try {
      const found = await getPlantIdentity(plantInstanceKey, ticket.signal);
      if (ticket.isCurrent()) setProfile(found);
    } catch (err) {
      if (ticket.isCurrent()) setProfile(isProfileMissing(err) ? 'none' : 'failed');
    }
  }, [beginProfile, canEdit, plantInstanceKey]);
  useEffect(() => {
    void loadProfile();
  }, [loadProfile]);
  const identity = profile !== null && typeof profile === 'object' ? profile : null;

  const load = useCallback(async () => {
    if (isRangeInvalid(filters)) return;
    const ticket = beginLoad();
    setLoading(true);
    setLoadingMore(false);
    setError(null);
    try {
      const page = await listPlantTimeline(plantInstanceKey, timelineParams(filters), ticket.signal);
      if (!ticket.isCurrent()) return;
      setEvents(page.items);
      setNextCursor(page.next_cursor);
    } catch (err) {
      if (ticket.isCurrent()) setError(errorKey(err, 'errors.loadFailed'));
    } finally {
      if (ticket.isCurrent()) setLoading(false);
    }
  }, [beginLoad, filters, plantInstanceKey]);

  useEffect(() => {
    void load();
  }, [load]);

  // The list on the page still belongs to the last valid days; there is nothing to page through for these.
  const rangeInvalid = isRangeInvalid(filters);
  const loadMore = async () => {
    if (loadingMore || nextCursor === null || rangeInvalid) return;
    const ticket = beginLoad();
    setLoadingMore(true);
    try {
      const page = await listPlantTimeline(
        plantInstanceKey,
        { ...timelineParams(filters), cursor: nextCursor },
        ticket.signal,
      );
      if (!ticket.isCurrent()) return;
      setEvents((shown) => [...shown, ...page.items]);
      setNextCursor(page.next_cursor);
    } catch (err) {
      if (ticket.isCurrent()) handleError(err);
    } finally {
      if (ticket.isCurrent()) setLoadingMore(false);
    }
  };

  /** Counts what may have changed which photos the profile shows. */
  const [changes, setChanges] = useState(0);
  const replaceEvent = useCallback((read: PlantTimelineEvent, isSeenDifferently: boolean) => {
    setEvents((shown) => shown.map((event) => (event.key === read.key ? read : event)));
    if (isSeenDifferently) setChanges((count) => count + 1);
  }, []);
  /**
   * PS-UX-018 — then and now stands above the list, so the list must not be there before it: it would move away under
   * somebody's finger. After a choice the dialog covers the page until the photos are right. Nothing is said when they
   * cannot be read: nobody came here for them.
   */
  const readPair = useCallback(
    (signal: AbortSignal) =>
      getPlantBeforeAfter(plantInstanceKey, signal, { timeout: COMPARISON_TIMEOUT_MS }),
    [plantInstanceKey],
  );
  const { data: pair, isPending: isPairPending } = useProfilePart(readPair, {
    version: String(changes),
  });
  const asksWho = choosing !== null && (!choosing.isDone || isPairPending);
  const isListPending = loading || (isPairPending && !asksWho && error === null);

  const headingRef = useRef<HTMLHeadingElement>(null);
  /** Counts the times the list was read again after a choice: the row the focus came from may be gone. */
  const [rereads, setRereads] = useState(0);
  useEffect(() => {
    if (rereads > 0) headingRef.current?.focus();
  }, [rereads]);

  // The button that loaded the last page is gone; keep the keyboard where the list goes on.
  const pagedRef = useRef(false);
  useEffect(() => {
    if (nextCursor !== null) pagedRef.current = true;
    else if (pagedRef.current && !loading) {
      pagedRef.current = false;
      if (document.activeElement === document.body) endRef.current?.focus();
    }
  }, [nextCursor, loading]);

  const reload = () => {
    setChoosing(null);
    setChanges((count) => count + 1);
    // A filter could hide the entry just written.
    if (hasFilters(filters)) setFilters(NO_TIMELINE_FILTERS);
    else void load();
  };

  const groups = useMemo(() => groupEvents(events), [events]);
  const filtered = hasFilters(filters);
  const reachesPlanting = events.some((event) => event.event_type === 'planted');
  const endKey = filtered
    ? 'pages.plantTimeline.endOfMatches'
    : reachesPlanting
      ? 'pages.plantTimeline.end'
      : 'pages.plantTimeline.olderMissing';

  return (
    <Box data-testid="plant-timeline-tab" sx={{ maxWidth: 960 }}>
      <Box
        sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 2, mb: 2 }}
      >
        <Box sx={{ flex: '1 1 260px' }}>
          <Typography
            ref={headingRef}
            tabIndex={-1}
            component="h2"
            variant="subtitle1"
            sx={{ fontWeight: 600, outline: 'none' }}
          >
            {t('pages.plantTimeline.sectionTitle')}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {t('pages.plantTimeline.intro')}
          </Typography>
        </Box>
        {canRecord && (
          <Button
            variant="contained"
            startIcon={<EmojiEventsIcon />}
            onClick={() => setDialogOpen(true)}
            sx={{ minHeight: 44, alignSelf: 'flex-start' }}
            data-testid="timeline-record-milestone"
          >
            {t('pages.plantTimeline.recordMilestone')}
          </Button>
        )}
      </Box>

      {canEdit && <TimelineBackfill plantInstanceKey={plantInstanceKey} onRefresh={reload} />}

      {canRecord && profile === 'none' && (
        <Typography variant="body2" sx={{ mb: 2 }} data-testid="timeline-profile-pointer">
          {t('pages.plantTimeline.visibility.noProfile')}{' '}
          <Link component={RouterLink} to={{ hash: 'identity' }}>
            {t('pages.plantTimeline.visibility.toProfile')}
          </Link>
        </Typography>
      )}
      {canEdit && profile === 'failed' && (
        <Alert
          severity="warning"
          action={
            <Button color="inherit" onClick={() => void loadProfile()} sx={{ minHeight: 48 }}>
              {t('common.retry')}
            </Button>
          }
          sx={{ mb: 2 }}
          data-testid="timeline-profile-failed"
        >
          {t('pages.plantTimeline.visibility.profileFailed')}
        </Alert>
      )}

      <TimelineFilters value={filters} onChange={setFilters} />

      {pair && <TimelineComparison pair={pair} />}

      <Box role="status" sx={visuallyHidden} data-testid="timeline-live-region">
        {!isListPending && !error && events.length > 0
          ? t('pages.plantTimeline.loaded', { count: events.length })
          : ''}
      </Box>

      {isListPending ? (
        <LoadingSkeleton variant="card" />
      ) : error ? (
        <ErrorDisplay error={error} onRetry={load} />
      ) : events.length === 0 ? (
        <EmptyState
          message={t(filtered ? 'pages.plantTimeline.noMatchTitle' : 'pages.plantTimeline.emptyTitle')}
          description={t(
            filtered ? 'pages.plantTimeline.noMatchDescription' : 'pages.plantTimeline.emptyDescription',
          )}
        />
      ) : (
        <>
          <Box component="ul" sx={{ m: 0, p: 0 }} data-testid="timeline-list">
            {groups.map((group) => (
              <TimelineItem
                key={group.events[0].key}
                group={group}
                onChoose={
                  identity ? (event) => setChoosing({ event, isDone: false }) : undefined
                }
              />
            ))}
          </Box>
          {nextCursor !== null ? (
            <Button
              onClick={() => void loadMore()}
              // Not `disabled` or `loading`: both would take the focus away from the button.
              aria-disabled={loadingMore || rangeInvalid}
              aria-busy={loadingMore}
              startIcon={loadingMore ? <CircularProgress size={16} color="inherit" aria-hidden /> : undefined}
              sx={{ minHeight: 44 }}
              data-testid="timeline-load-more"
            >
              {t(loadingMore ? 'common.loading' : 'pages.plantTimeline.loadMore')}
            </Button>
          ) : (
            <Typography
              ref={endRef}
              tabIndex={-1}
              variant="body2"
              color="text.secondary"
              data-testid="timeline-end"
            >
              {t(endKey)}
            </Typography>
          )}
        </>
      )}

      {asksWho && identity && (
        <EventVisibilityDialog
          plantInstanceKey={plantInstanceKey}
          event={choosing.event}
          identity={identity}
          onClose={(isSaved) =>
            setChoosing((open) => (open && isSaved ? { ...open, isDone: true } : null))
          }
          onRead={replaceEvent}
          onOutdated={() => {
            setChoosing(null);
            setRereads((count) => count + 1);
            setChanges((count) => count + 1);
            void loadProfile();
            void load();
          }}
        />
      )}

      <DiaryEntryDialog
        open={dialogOpen}
        plantInstanceKey={plantInstanceKey}
        entry={null}
        milestoneOnly
        onClose={() => setDialogOpen(false)}
        onSaved={reload}
      />
    </Box>
  );
}
