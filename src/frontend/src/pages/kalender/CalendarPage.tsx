import { useEffect, useState, useMemo, useCallback, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Box from '@mui/material/Box';
import Paper from '@mui/material/Paper';
import Typography from '@mui/material/Typography';
import IconButton from '@mui/material/IconButton';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import FilterListIcon from '@mui/icons-material/FilterList';
import Popover from '@mui/material/Popover';
import Tabs from '@mui/material/Tabs';
import Tab from '@mui/material/Tab';
import DataTable from '@/components/common/DataTable';
import { isWeatherRelevantSiteType } from '@/pages/standorte/siteForm';
import type { Column } from '@/components/common/DataTable';
import Collapse from '@mui/material/Collapse';
import TextField from '@mui/material/TextField';
import Dialog from '@mui/material/Dialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import DialogActions from '@mui/material/DialogActions';
import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import ListItemText from '@mui/material/ListItemText';
import ListItemSecondaryAction from '@mui/material/ListItemSecondaryAction';
import Tooltip from '@mui/material/Tooltip';
import Divider from '@mui/material/Divider';
import MenuItem from '@mui/material/MenuItem';
import Select from '@mui/material/Select';
import InputLabel from '@mui/material/InputLabel';
import FormControl from '@mui/material/FormControl';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import TodayIcon from '@mui/icons-material/Today';
import CalendarViewMonthIcon from '@mui/icons-material/CalendarViewMonth';
import ViewListIcon from '@mui/icons-material/ViewList';
import GrassIcon from '@mui/icons-material/Grass';
import BarChartIcon from '@mui/icons-material/BarChart';
import RssFeedIcon from '@mui/icons-material/RssFeed';
import RefreshIcon from '@mui/icons-material/Refresh';
import DeleteIcon from '@mui/icons-material/Delete';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import AddIcon from '@mui/icons-material/Add';
import StarIcon from '@mui/icons-material/Star';
import TimelineIcon from '@mui/icons-material/Timeline';
import SowingCalendarView from './SowingCalendarView';
import SeasonOverviewView from './SeasonOverviewView';
import PhaseTimelineView from './PhaseTimelineView';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutlined';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import PageTitle from '@/components/layout/PageTitle';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import EmptyState from '@/components/common/EmptyState';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import CalendarFeedUrlDialog from './CalendarFeedUrlDialog';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import {
  fetchCalendarEvents,
  fetchCalendarFeeds,
  createCalendarFeed,
  deleteCalendarFeed,
  regenerateCalendarFeedToken,
  fetchSowingCalendar,
  fetchSeasonOverview,
} from '@/store/slices/calendarSlice';
import { fetchSites } from '@/store/slices/sitesSlice';
import { useNotification } from '@/hooks/useNotification';
import { useTabUrl } from '@/hooks/useTabUrl';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useSowingFavorites } from '@/hooks/useSowingFavorites';
import { isPlainPrimaryClick } from '@/utils/isPlainPrimaryClick';
import { useRequestLanguage } from '@/hooks/useRequestLanguage';
import { confirmReminder } from '@/api/endpoints/careReminders';
import type { CalendarEvent, CalendarEventCategory, CalendarFeed } from '@/api/types';
import { getEventCategoryColor } from '@/theme/domainColors';
import { readableTextOn } from '@/theme/readableText';
import { kamiCalendar } from '@/assets/brand/illustrations';
import PlantFilterTree from './PlantFilterTree';
import { formatDateWith, formatTime, formatWeekdayNames } from '@/utils/formatting';

// ── Constants ────────────────────────────────────────────────────────

const ALL_CATEGORIES: CalendarEventCategory[] = [
  'training',
  'pruning',
  'transplanting',
  'feeding',
  'ipm',
  'harvest',
  'maintenance',
  'phase_transition',
  'tank_maintenance',
  'watering_forecast',
  'custom',
];

const CATEGORY_I18N_KEYS: Record<CalendarEventCategory, string> = {
  training: 'pages.calendar.training',
  pruning: 'pages.calendar.pruning',
  transplanting: 'pages.calendar.transplanting',
  feeding: 'pages.calendar.feeding',
  ipm: 'pages.calendar.ipm',
  harvest: 'pages.calendar.harvest',
  maintenance: 'pages.calendar.maintenance',
  phase_transition: 'pages.calendar.phaseTransition',
  tank_maintenance: 'pages.calendar.tankMaintenance',
  watering_forecast: 'pages.calendar.wateringForecast',
  custom: 'pages.calendar.custom',
};

// #3018 (audit N-19, UI-NFR-005 R-001) — the view is part of the URL (`/kalender#list`), like every other
// tabbed page (`useTabUrl`): a reload, a bookmark and Back/Forward restore it. The first view has no fragment,
// so the old `/kalender` still opens the month view.
const VIEW_MODES = ['month', 'list', 'phases', 'sowing', 'season'] as const;
type ViewMode = (typeof VIEW_MODES)[number];

// ── Helpers ──────────────────────────────────────────────────────────

function getMonthStart(year: number, month: number): Date {
  return new Date(year, month, 1);
}

function getMonthEnd(year: number, month: number): Date {
  return new Date(year, month + 1, 0);
}

function getDaysInMonth(year: number, month: number): number {
  return new Date(year, month + 1, 0).getDate();
}

function getFirstDayOfWeek(year: number, month: number): number {
  const day = new Date(year, month, 1).getDay();
  // Convert from Sunday=0 to Monday=0
  return day === 0 ? 6 : day - 1;
}

function formatDateISO(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function isSameDay(dateStr: string | null, year: number, month: number, day: number): boolean {
  if (!dateStr) return false;
  const d = new Date(dateStr);
  return d.getFullYear() === year && d.getMonth() === month && d.getDate() === day;
}

// ── Component ────────────────────────────────────────────────────────

function getEventLink(event: CalendarEvent): string | null {
  if (event.source === 'phase_transition') {
    const meta = event.metadata as Record<string, string>;
    if (meta?.plant_instance_key) {
      return `/pflanzen/plant-instances/${meta.plant_instance_key}`;
    }
  }
  if (event.task_key) {
    return `/aufgaben/tasks/${event.task_key}`;
  }
  return null;
}

/** Visible focus for the links and entries of the day popover (#3047). */
const popoverLinkFocus = {
  outline: '2px solid',
  outlineColor: 'primary.main',
  outlineOffset: 1,
} as const;

function getRunLink(runKey: string): string {
  return `/durchlaeufe/planting-runs/${runKey}`;
}

/** Date of a calendar event in the UI language; '' when absent. */
function formatEventDate(dateStr: string | null): string {
  if (!dateStr) return '';
  return formatDateWith(dateStr, { day: '2-digit', month: '2-digit', year: 'numeric' });
}

/** Time of a calendar event in the UI language; '' when absent. */
function formatEventTime(dateStr: string | null): string {
  if (!dateStr) return '';
  return formatTime(dateStr);
}

export default function CalendarPage() {
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  // Sowing-calendar labels are worded by the server in the UI language: reload on a switch (#2902).
  const requestLanguage = useRequestLanguage();
  const notification = useNotification();
  // `require_permission(CALENDAR_FEED, DELETE)` is lead-only (REQ-049 §2.3) (#1467).
  const { canDelete } = useTenantPermissions();
  const { events, feeds, loading, feedsLoading, sowingEntries, sowingFrostConfig, sowingYear, sowingLoading, seasonOverview, seasonLoading } = useAppSelector((state) => state.calendar);
  const { sites } = useAppSelector((state) => state.sites);

  const today = new Date();
  const [currentYear, setCurrentYear] = useState(today.getFullYear());
  const [currentMonth, setCurrentMonth] = useState(today.getMonth());
  const [viewIndex, setViewIndex] = useTabUrl(VIEW_MODES);
  const viewMode: ViewMode = VIEW_MODES[viewIndex];
  const setViewMode = useCallback((mode: ViewMode) => setViewIndex(VIEW_MODES.indexOf(mode)), [setViewIndex]);
  const [filtersExpanded, setFiltersExpanded] = useState(!fullScreen);
  const [selectedSiteKey, setSelectedSiteKey] = useState<string>('');
  const [selectedCategories, setSelectedCategories] = useState<Set<CalendarEventCategory>>(
    new Set(ALL_CATEGORIES),
  );
  const [feedsSectionOpen, setFeedsSectionOpen] = useState(false);
  const [createFeedDialogOpen, setCreateFeedDialogOpen] = useState(false);
  const [newFeedName, setNewFeedName] = useState('');
  // Locks the save button while the create request runs, so a double click issues one feed.
  const [creatingFeed, setCreatingFeed] = useState(false);
  const [deleteFeedKey, setDeleteFeedKey] = useState<string | null>(null);
  const [deleteFeedName, setDeleteFeedName] = useState('');
  const [deletingFeed, setDeletingFeed] = useState(false);
  // #2171: rotating replaces the URL every subscribed calendar uses, so it is confirmed first.
  const [rotateFeed, setRotateFeed] = useState<{ key: string; name: string } | null>(null);
  const [rotatingFeed, setRotatingFeed] = useState(false);
  // The subscription URL of a feed just created or rotated — shown once, then discarded (#2171).
  const [issuedFeedUrl, setIssuedFeedUrl] = useState<{ name: string; url: string } | null>(null);
  const [showFavoritesOnly, setShowFavoritesOnly] = useState(false);

  // Plant tree filter state
  const [checkedPlantKeys, setCheckedPlantKeys] = useState<Set<string> | null>(null); // null = all checked (initial)
  const [expandedRuns, setExpandedRuns] = useState<Set<string>>(new Set());

  // Sowing calendar favorites (shared hook)
  const { favorites: sowingFavorites, toggleFavorite: handleToggleSowingFavorite } = useSowingFavorites();

  // Event popover state
  const [popoverAnchor, setPopoverAnchor] = useState<HTMLElement | null>(null);
  const [popoverEvent, setPopoverEvent] = useState<CalendarEvent | null>(null);

  // Day detail popover
  const [dayPopoverAnchor, setDayPopoverAnchor] = useState<HTMLElement | null>(null);
  const [dayPopoverDate, setDayPopoverDate] = useState<{ year: number; month: number; day: number } | null>(
    null,
  );

  // Month grid keyboard model (#3017, L-10): one tab stop, the arrow keys move between days.
  const monthGridRef = useRef<HTMLDivElement>(null);
  // Remembered per month, so paging to another month starts on its own default day.
  const [focusedDay, setFocusedDay] = useState<{ month: string; day: number } | null>(null);

  // Fetch events when month changes
  useEffect(() => {
    const start = formatDateISO(getMonthStart(currentYear, currentMonth));
    const end = formatDateISO(getMonthEnd(currentYear, currentMonth));
    dispatch(fetchCalendarEvents({ start, end }));
  }, [dispatch, currentYear, currentMonth]);

  // Fetch feeds once
  useEffect(() => {
    dispatch(fetchCalendarFeeds({}));
  }, [dispatch]);

  // Fetch sites for site selector
  useEffect(() => {
    if (sites.length === 0) {
      dispatch(fetchSites({ all: true }));
    }
  }, [dispatch, sites.length]);

  // Derive all plant keys from events for the tree filter
  const allEventPlantKeys = useMemo(() => {
    const keys = new Set<string>();
    for (const ev of events) {
      const meta = ev.metadata as Record<string, string> | undefined;
      const pk = meta?.plant_instance_key || ev.plant_key;
      if (pk) keys.add(pk);
    }
    return keys;
  }, [events]);

  // Effective checked keys: null means "all checked" (initial state)
  const effectiveCheckedKeys = useMemo(
    () => checkedPlantKeys ?? allEventPlantKeys,
    [checkedPlantKeys, allEventPlantKeys],
  );

  // Fetch sowing calendar when view mode or site changes
  useEffect(() => {
    if (viewMode === 'sowing') {
      dispatch(fetchSowingCalendar({ siteId: selectedSiteKey || undefined, year: currentYear }));
    }
  }, [dispatch, viewMode, selectedSiteKey, currentYear, requestLanguage]);

  // Fetch season overview when view mode or site changes
  useEffect(() => {
    if (viewMode === 'season') {
      dispatch(fetchSeasonOverview({ siteId: selectedSiteKey || undefined, year: currentYear }));
    }
  }, [dispatch, viewMode, selectedSiteKey, currentYear]);

  // Filter events by selected categories + plant tree filter
  const isPlantFiltering = checkedPlantKeys !== null && effectiveCheckedKeys.size < allEventPlantKeys.size;
  const filteredEvents = useMemo(() => {
    let result = events.filter((e) => selectedCategories.has(e.category as CalendarEventCategory));
    if (isPlantFiltering) {
      result = result.filter((e) => {
        const meta = e.metadata as Record<string, string> | undefined;
        const pk = meta?.plant_instance_key || e.plant_key;
        // Events without plant association pass through
        if (!pk) return true;
        return effectiveCheckedKeys.has(pk);
      });
    }
    return result;
  }, [events, selectedCategories, isPlantFiltering, effectiveCheckedKeys]);

  // Grouped day entry: either a single event or a collapsed run group
  type DayEntry = { type: 'event'; event: CalendarEvent } | { type: 'run'; runKey: string; runName: string; events: CalendarEvent[]; color: string };

  // Group events by date for the month grid — collapse run instances into single entries
  const eventsByDay = useMemo(() => {
    const map = new Map<number, CalendarEvent[]>();
    for (const event of filteredEvents) {
      if (event.start) {
        const d = new Date(event.start);
        if (d.getFullYear() === currentYear && d.getMonth() === currentMonth) {
          const day = d.getDate();
          const existing = map.get(day) ?? [];
          existing.push(event);
          map.set(day, existing);
        }
      }
    }
    return map;
  }, [filteredEvents, currentYear, currentMonth]);

  // Build grouped entries per day (runs collapsed)
  const groupedByDay = useMemo(() => {
    const map = new Map<number, DayEntry[]>();
    for (const [day, dayEvents] of eventsByDay) {
      const entries: DayEntry[] = [];
      const runBuckets = new Map<string, CalendarEvent[]>();
      for (const ev of dayEvents) {
        const meta = ev.metadata as Record<string, string> | undefined;
        const rk = meta?.run_key;
        if (rk) {
          const bucket = runBuckets.get(rk) ?? [];
          bucket.push(ev);
          runBuckets.set(rk, bucket);
        } else {
          entries.push({ type: 'event', event: ev });
        }
      }
      for (const [runKey, runEvents] of runBuckets) {
        const meta = runEvents[0].metadata as Record<string, string>;
        entries.push({
          type: 'run',
          runKey,
          runName: meta?.run_name ?? runKey,
          events: runEvents,
          color: runEvents[0].color || getEventCategoryColor(theme, runEvents[0].category),
        });
      }
      map.set(day, entries);
    }
    return map;
  }, [eventsByDay, theme]);

  // Sort events for list view
  const sortedEvents = useMemo(
    () =>
      [...filteredEvents].sort((a, b) => {
        if (!a.start) return 1;
        if (!b.start) return -1;
        return new Date(a.start).getTime() - new Date(b.start).getTime();
      }),
    [filteredEvents],
  );

  // Events for a specific day (for day popover)
  const dayPopoverEvents = useMemo(() => {
    if (!dayPopoverDate) return [];
    return filteredEvents.filter((e) =>
      isSameDay(e.start, dayPopoverDate.year, dayPopoverDate.month, dayPopoverDate.day),
    );
  }, [filteredEvents, dayPopoverDate]);

  // Group day popover events: phase_transition events grouped by planting run, rest ungrouped
  const dayPopoverGrouped = useMemo(() => {
    const phaseEvents: CalendarEvent[] = [];
    const otherEvents: CalendarEvent[] = [];
    for (const ev of dayPopoverEvents) {
      if (ev.source === 'phase_transition') {
        phaseEvents.push(ev);
      } else {
        otherEvents.push(ev);
      }
    }
    // Group phase events by run_key (or '' for no run)
    const runGroups = new Map<string, { runName: string; runKey: string; events: CalendarEvent[] }>();
    for (const ev of phaseEvents) {
      const meta = ev.metadata as Record<string, string>;
      const rk = meta?.run_key ?? '';
      if (!runGroups.has(rk)) {
        runGroups.set(rk, { runKey: rk, runName: meta?.run_name ?? '', events: [] });
      }
      runGroups.get(rk)!.events.push(ev);
    }
    return { runGroups: [...runGroups.values()], otherEvents };
  }, [dayPopoverEvents]);

  // ── Navigation ───────────────────────────────────────────────────

  const goToPreviousMonth = useCallback(() => {
    if (currentMonth === 0) {
      setCurrentYear((y) => y - 1);
      setCurrentMonth(11);
    } else {
      setCurrentMonth((m) => m - 1);
    }
  }, [currentMonth]);

  const goToNextMonth = useCallback(() => {
    if (currentMonth === 11) {
      setCurrentYear((y) => y + 1);
      setCurrentMonth(0);
    } else {
      setCurrentMonth((m) => m + 1);
    }
  }, [currentMonth]);

  const goToToday = useCallback(() => {
    const now = new Date();
    setCurrentYear(now.getFullYear());
    setCurrentMonth(now.getMonth());
  }, []);

  // ── Category toggle ──────────────────────────────────────────────

  const toggleCategory = useCallback((category: CalendarEventCategory) => {
    setSelectedCategories((prev) => {
      const next = new Set(prev);
      if (next.has(category)) {
        next.delete(category);
      } else {
        next.add(category);
      }
      return next;
    });
  }, []);

  // ── Event popover ────────────────────────────────────────────────

  const handleEventClick = useCallback(
    (event: React.MouseEvent<HTMLElement>, calendarEvent: CalendarEvent) => {
      event.stopPropagation();
      setPopoverAnchor(event.currentTarget);
      setPopoverEvent(calendarEvent);
    },
    [],
  );

  const handleClosePopover = useCallback(() => {
    setPopoverAnchor(null);
    setPopoverEvent(null);
  }, []);

  // ── Day popover ──────────────────────────────────────────────────

  const handleDayClick = useCallback(
    (event: React.MouseEvent<HTMLElement>, year: number, month: number, day: number) => {
      const dayEvents = eventsByDay.get(day) ?? [];
      if (dayEvents.length > 0) {
        setDayPopoverAnchor(event.currentTarget);
        setDayPopoverDate({ year, month, day });
      }
    },
    [eventsByDay],
  );

  const handleCloseDayPopover = useCallback(() => {
    setDayPopoverAnchor(null);
    setDayPopoverDate(null);
  }, []);

  // A link inside a popover (#3047): the router follows a plain click, so the popover closes with it.
  // A Ctrl/Cmd/Shift click opens the target in a new tab and leaves this one where it is — the popover
  // stays open so the next entry can be opened too. (A middle click fires no `click` at all.)
  const closeDayPopoverOnPlainClick = useCallback(
    (e: React.MouseEvent<HTMLElement>) => {
      if (isPlainPrimaryClick(e)) handleCloseDayPopover();
    },
    [handleCloseDayPopover],
  );
  const closePopoverOnPlainClick = useCallback(
    (e: React.MouseEvent<HTMLElement>) => {
      if (isPlainPrimaryClick(e)) handleClosePopover();
    },
    [handleClosePopover],
  );

  // ── Feed management ──────────────────────────────────────────────

  const handleCreateFeed = useCallback(async () => {
    if (!newFeedName.trim() || creatingFeed) return;
    setCreatingFeed(true);
    try {
      const issued = await dispatch(
        createCalendarFeed({
          name: newFeedName.trim(),
          filters: { categories: [...selectedCategories] },
        }),
      ).unwrap();
      notification.success(t('common.saved'));
      setNewFeedName('');
      setCreateFeedDialogOpen(false);
      setIssuedFeedUrl({ name: issued.name, url: issued.ical_url });
    } catch {
      // The dialog stays open with the typed name, so the member can simply retry.
      notification.error(t('common.retry'));
    } finally {
      setCreatingFeed(false);
    }
  }, [dispatch, newFeedName, creatingFeed, selectedCategories, notification, t]);

  const handleDeleteFeed = useCallback(async () => {
    if (!deleteFeedKey) return;
    setDeletingFeed(true);
    try {
      await dispatch(deleteCalendarFeed(deleteFeedKey)).unwrap();
      notification.success(t('common.saved'));
      setDeleteFeedKey(null);
      setDeleteFeedName('');
    } catch {
      notification.error(t('common.retry'));
    } finally {
      setDeletingFeed(false);
    }
  }, [dispatch, deleteFeedKey, notification, t]);

  const handleRegenerateToken = useCallback(async () => {
    if (!rotateFeed) return;
    setRotatingFeed(true);
    try {
      const issued = await dispatch(regenerateCalendarFeedToken(rotateFeed.key)).unwrap();
      setRotateFeed(null);
      setIssuedFeedUrl({ name: issued.name, url: issued.ical_url });
    } catch {
      notification.error(t('common.retry'));
    } finally {
      setRotatingFeed(false);
    }
  }, [dispatch, rotateFeed, notification, t]);

  const handleCopyUrl = useCallback(
    async (url: string) => {
      try {
        await navigator.clipboard.writeText(url);
        notification.success(t('pages.calendar.urlCopied'));
      } catch {
        // No clipboard (insecure context, denied permission): the URL is still in the
        // dialog's field, and this is the only moment it exists — say so (#2171).
        notification.error(t('pages.calendar.urlCopyFailed'));
      }
    },
    [notification, t],
  );

  // ── Watering confirmation ────────────────────────────────────────

  const [confirmingWatering, setConfirmingWatering] = useState<string | null>(null);

  const handleConfirmWatering = useCallback(
    async (plantKey: string) => {
      setConfirmingWatering(plantKey);
      try {
        await confirmReminder(plantKey, 'watering');
        notification.success(t('pages.calendar.wateringConfirmed'));
        handleClosePopover();
        handleCloseDayPopover();
        // Re-fetch calendar events so forecasts update
        const start = formatDateISO(getMonthStart(currentYear, currentMonth));
        const end = formatDateISO(getMonthEnd(currentYear, currentMonth));
        dispatch(fetchCalendarEvents({ start, end }));
      } catch {
        notification.error(t('common.retry'));
      } finally {
        setConfirmingWatering(null);
      }
    },
    [dispatch, currentYear, currentMonth, notification, t, handleClosePopover, handleCloseDayPopover],
  );

  // ── Format date for display ──────────────────────────────────────

  // Formatted on every render, not memoized: the helpers read the active language, and a
  // memo keyed on it would list a dependency its body does not reference.
  const formatMonthYear = formatDateWith(new Date(currentYear, currentMonth, 1), {
    month: 'long',
    year: 'numeric',
  });

  // ── Weekday headers ──────────────────────────────────────────────

  const weekdayHeaders = formatWeekdayNames('short');

  // ── Render month grid ────────────────────────────────────────────

  const daysInMonth = getDaysInMonth(currentYear, currentMonth);
  const firstDayOfWeek = getFirstDayOfWeek(currentYear, currentMonth);
  const totalCells = Math.ceil((firstDayOfWeek + daysInMonth) / 7) * 7;
  const isToday = (day: number) =>
    today.getFullYear() === currentYear && today.getMonth() === currentMonth && today.getDate() === day;

  // The roving tab stop: the last focused day, else today in the current month, else the 1st.
  const monthId = `${currentYear}-${currentMonth}`;
  const activeDay =
    focusedDay !== null && focusedDay.month === monthId
      ? focusedDay.day
      : today.getFullYear() === currentYear && today.getMonth() === currentMonth
        ? today.getDate()
        : 1;

  const focusDay = (day: number) => {
    const target = Math.min(Math.max(day, 1), daysInMonth);
    setFocusedDay({ month: monthId, day: target });
    monthGridRef.current?.querySelector<HTMLElement>(`[data-day="${target}"]`)?.focus();
  };

  // WAI-ARIA grid keys: arrows move a day / a week, Home/End jump to the week's edges,
  // Enter/Space open the day. Keys pressed on an entry inside the cell belong to that entry.
  const handleGridKeyDown = (e: React.KeyboardEvent<HTMLElement>, day: number) => {
    if (e.target !== e.currentTarget) return;
    const column = (firstDayOfWeek + day - 1) % 7;
    const moves: Record<string, number> = {
      ArrowLeft: day - 1,
      ArrowRight: day + 1,
      ArrowUp: day - 7,
      ArrowDown: day + 7,
      Home: day - column,
      End: day + (6 - column),
    };
    if (e.key in moves) {
      e.preventDefault();
      focusDay(moves[e.key]);
      return;
    }
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      handleDayClick(e as unknown as React.MouseEvent<HTMLElement>, currentYear, currentMonth, day);
    }
  };

  const renderMonthGrid = () => {
    const rows: React.ReactNode[] = [];
    let cells: React.ReactNode[] = [];
    const maxEntriesShown = 3;

    for (let i = 0; i < totalCells; i++) {
      const dayNum = i - firstDayOfWeek + 1;
      const isValidDay = dayNum >= 1 && dayNum <= daysInMonth;
      const dayEvents = isValidDay ? eventsByDay.get(dayNum) ?? [] : [];
      const dayEntries = isValidDay ? groupedByDay.get(dayNum) ?? [] : [];
      const overflowCount = dayEntries.length - maxEntriesShown;

      cells.push(
        <Box
          key={i}
          role="gridcell"
          onClick={isValidDay ? (e) => handleDayClick(e, currentYear, currentMonth, dayNum) : undefined}
          tabIndex={isValidDay ? (dayNum === activeDay ? 0 : -1) : undefined}
          aria-label={
            isValidDay
              ? `${dayNum}. ${formatMonthYear}${
                  dayEntries.length > 0 ? `, ${t('pages.calendar.dayEntryCount', { count: dayEntries.length })}` : ''
                }`
              : undefined
          }
          aria-current={isValidDay && isToday(dayNum) ? 'date' : undefined}
          onFocus={isValidDay ? () => setFocusedDay({ month: monthId, day: dayNum }) : undefined}
          onKeyDown={isValidDay ? (e) => handleGridKeyDown(e, dayNum) : undefined}
          data-day={isValidDay ? dayNum : undefined}
          data-testid={isValidDay ? `calendar-day-${dayNum}` : undefined}
          sx={{
            flex: '1 0 calc(100% / 7)',
            minHeight: { xs: '3.5rem', sm: '5.5rem', md: '7rem' },
            border: 1,
            borderColor: 'divider',
            p: { xs: 0.25, sm: 0.5 },
            cursor: isValidDay && dayEvents.length > 0 ? 'pointer' : 'default',
            bgcolor: isValidDay
              ? isToday(dayNum)
                ? 'action.selected'
                : 'background.paper'
              : 'action.disabledBackground',
            overflow: 'hidden',
            '&:hover': isValidDay && dayEvents.length > 0 ? { bgcolor: 'action.hover' } : {},
            '&:focus-visible': { outline: '2px solid', outlineColor: 'primary.main', outlineOffset: -2 },
          }}
        >
          {isValidDay && (
            <>
              <Typography
                variant="caption"
                sx={{
                  fontWeight: isToday(dayNum) ? 700 : 500,
                  color: isToday(dayNum) ? 'primary.main' : 'text.secondary',
                  display: 'block',
                  lineHeight: 1.4,
                  mb: 0.25,
                }}
              >
                {dayNum}
              </Typography>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                {dayEntries.slice(0, maxEntriesShown).map((entry) => {
                  if (entry.type === 'run') {
                    const entryColor = entry.color;
                    return (
                      <Box
                        key={`run-${entry.runKey}`}
                        component="span"
                        data-testid={`calendar-run-entry-${entry.runKey}`}
                        sx={{
                          display: 'block',
                          borderLeft: `3px solid ${entryColor}`,
                          bgcolor: `${entryColor}18`,
                          borderRadius: '0 3px 3px 0',
                          px: 0.5,
                          py: '1px',
                          cursor: 'pointer',
                          overflow: 'hidden',
                          whiteSpace: 'nowrap',
                          textOverflow: 'ellipsis',
                          fontSize: '0.65rem',
                          lineHeight: 1.3,
                          color: 'text.primary',
                          '&:hover': { bgcolor: `${entryColor}30` },
                        }}
                      >
                        {entry.runName} ({entry.events.length})
                      </Box>
                    );
                  }
                  const ev = entry.event;
                  const evColor = ev.color || getEventCategoryColor(theme, ev.category);
                  return (
                    <Box
                      key={ev.id}
                      component="span"
                      onClick={(e) => { e.stopPropagation(); handleEventClick(e, ev); }}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          handleEventClick(e as unknown as React.MouseEvent<HTMLElement>, ev);
                        }
                      }}
                      role="button"
                      // The grid is a single tab stop; keyboard users open an entry through its
                      // day (Enter), whose popover lists every entry of that day.
                      tabIndex={-1}
                      data-testid={`calendar-event-dot-${ev.id}`}
                      sx={{
                        display: 'block',
                        borderLeft: `3px solid ${evColor}`,
                        bgcolor: `${evColor}18`,
                        borderRadius: '0 3px 3px 0',
                        px: 0.5,
                        py: '1px',
                        cursor: 'pointer',
                        overflow: 'hidden',
                        whiteSpace: 'nowrap',
                        textOverflow: 'ellipsis',
                        fontSize: '0.65rem',
                        lineHeight: 1.3,
                        color: 'text.primary',
                        '&:hover': { bgcolor: `${evColor}30` },
                      }}
                    >
                      {ev.title}
                    </Box>
                  );
                })}
                {overflowCount > 0 && (
                  <Typography
                    variant="caption"
                    sx={{
                      color: 'text.secondary',
                      fontSize: '0.6rem',
                      lineHeight: 1.2,
                      fontWeight: 500,
                      cursor: 'pointer',
                      '&:hover': { color: 'primary.main' },
                    }}
                  >
                    +{overflowCount} {t('common.more')}
                  </Typography>
                )}
              </Box>
            </>
          )}
        </Box>,
      );

      if ((i + 1) % 7 === 0) {
        rows.push(
          <Box key={`row-${i}`} role="row" sx={{ display: 'flex' }}>
            {cells}
          </Box>,
        );
        cells = [];
      }
    }

    return rows;
  };

  // ── Render list view ─────────────────────────────────────────────

  const listColumns = useMemo<Column<CalendarEvent>[]>(() => [
    {
      id: 'date',
      label: t('common.createdAt'),
      sortable: true,
      sortFn: (a, b) => {
        if (!a.start) return 1;
        if (!b.start) return -1;
        return new Date(a.start).getTime() - new Date(b.start).getTime();
      },
      searchable: true,
      searchValue: (row) => formatEventDate(row.start),
      render: (event) => (
        <Typography variant="body2">
          {formatEventDate(event.start)}
          {!event.all_day && event.start && (
            <Typography component="span" variant="caption" sx={{ ml: 1, color: 'text.secondary' }}>
              {formatEventTime(event.start)}
            </Typography>
          )}
        </Typography>
      ),
    },
    {
      id: 'title',
      label: t('pages.calendar.title'),
      sortable: true,
      searchable: true,
      searchValue: (row) => row.title,
      render: (event) => <Typography variant="body2">{event.title}</Typography>,
    },
    {
      id: 'category',
      label: t('pages.calendar.categories'),
      sortable: true,
      searchValue: (row) => t(CATEGORY_I18N_KEYS[row.category as CalendarEventCategory] ?? 'pages.calendar.custom'),
      render: (event) => (
        <Chip
          size="small"
          label={t(CATEGORY_I18N_KEYS[event.category as CalendarEventCategory] ?? 'pages.calendar.custom')}
          sx={{
            bgcolor: event.color || getEventCategoryColor(theme, event.category),
            color: readableTextOn(event.color || getEventCategoryColor(theme, event.category)),
            fontWeight: 500,
          }}
        />
      ),
    },
  ], [t, theme]);

  const renderListView = () => (
    <DataTable<CalendarEvent>
      columns={listColumns}
      rows={sortedEvents}
      getRowKey={(event) => event.id}
      // An event with a detail page is a real row link (#3047); one without stays plain.
      getRowHref={getEventLink}
      emptyMessage={t('pages.calendar.noEvents')}
      emptyIllustration={kamiCalendar}
      variant="simple"
      ariaLabel={t('pages.calendar.title')}
    />
  );

  // ── Render feed item ─────────────────────────────────────────────

  const renderFeedItem = (feed: CalendarFeed) => (
    <ListItem key={feed.key} divider data-testid={`feed-item-${feed.key}`}>
      <ListItemText
        primary={feed.name}
        secondary={t('pages.calendar.feedUrlHidden')}
      />
      <ListItemSecondaryAction>
        <Tooltip title={t('pages.calendar.regenerateToken')}>
          <IconButton
            size="small"
            onClick={() => setRotateFeed({ key: feed.key, name: feed.name })}
            aria-label={t('pages.calendar.regenerateToken')}
            data-testid={`feed-regenerate-${feed.key}`}
          >
            <RefreshIcon fontSize="small" />
          </IconButton>
        </Tooltip>
        {canDelete && (
          <Tooltip title={t('pages.calendar.deleteFeed')}>
            <IconButton
              size="small"
              onClick={() => {
                setDeleteFeedKey(feed.key);
                setDeleteFeedName(feed.name);
              }}
              aria-label={t('pages.calendar.deleteFeed')}
              data-testid={`feed-delete-${feed.key}`}
            >
              <DeleteIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        )}
      </ListItemSecondaryAction>
    </ListItem>
  );

  // ── Main render ──────────────────────────────────────────────────

  return (
    <Box data-testid="calendar-page">
      <PageTitle title={t('pages.calendar.title')} />
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {t('pages.calendar.pageIntro')}
      </Typography>

      {/* Toolbar: navigation + contextual filters */}
      <Box sx={{ mb: 2 }}>
        <Box
          sx={{
            display: 'flex',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 1,
            mb: 1,
          }}
        >
          <IconButton
            onClick={goToPreviousMonth}
            aria-label={t('common.back')}
            data-testid="calendar-prev-month"
          >
            <ChevronLeftIcon />
          </IconButton>
          <Typography variant="h6" component="span" sx={{ minWidth: '10rem', textAlign: 'center' }}>
            {formatMonthYear}
          </Typography>
          <IconButton
            onClick={goToNextMonth}
            aria-label={t('pages.calendar.monthView')}
            data-testid="calendar-next-month"
          >
            <ChevronRightIcon />
          </IconButton>
          <Button
            variant="outlined"
            size="small"
            startIcon={<TodayIcon />}
            onClick={goToToday}
            data-testid="calendar-today-btn"
          >
            {t('pages.calendar.today')}
          </Button>
          {(viewMode === 'sowing' || viewMode === 'season') && (
            <FormControl size="small" sx={{ minWidth: 140, ml: { xs: 0, sm: 'auto' } }}>
              <InputLabel id="calendar-site-label">{t('entities.site')}</InputLabel>
              <Select
                labelId="calendar-site-label"
                value={selectedSiteKey}
                label={t('entities.site')}
                onChange={(e) => setSelectedSiteKey(e.target.value)}
                data-testid="calendar-site-select"
              >
                <MenuItem value="">{t('common.all')}</MenuItem>
                {sites.map((s) => (
                  <MenuItem key={s.key} value={s.key}>{s.name}</MenuItem>
                ))}
              </Select>
            </FormControl>
          )}
          {viewMode === 'sowing' && (
            <Chip
              icon={<StarIcon />}
              label={t('pages.calendar.sowingCalendar.showFavoritesOnly')}
              variant={showFavoritesOnly ? 'filled' : 'outlined'}
              color="warning"
              onClick={() => setShowFavoritesOnly((p) => !p)}
              data-testid="sowing-favorites-filter"
            />
          )}
        </Box>
        {/* View tabs — separate row for better Mobile usability */}
        <Tabs
          value={viewMode}
          onChange={(_e, val) => setViewMode(val as ViewMode)}
          variant="scrollable"
          scrollButtons="auto"
          allowScrollButtonsMobile
          aria-label={t('pages.calendar.title')}
          sx={{ minHeight: 40 }}
        >
          <Tab icon={<CalendarViewMonthIcon />} iconPosition="start" label={t('pages.calendar.monthView')} value="month" data-testid="calendar-view-month" sx={{ minHeight: 40, py: 0.5, textTransform: 'none' }} />
          <Tab icon={<ViewListIcon />} iconPosition="start" label={t('pages.calendar.listView')} value="list" data-testid="calendar-view-list" sx={{ minHeight: 40, py: 0.5, textTransform: 'none' }} />
          <Tab icon={<TimelineIcon />} iconPosition="start" label={t('pages.calendar.phaseTimeline.title')} value="phases" data-testid="calendar-view-phases" sx={{ minHeight: 40, py: 0.5, textTransform: 'none' }} />
          <Tab icon={<GrassIcon />} iconPosition="start" label={t('pages.calendar.sowingCalendar.title')} value="sowing" data-testid="calendar-view-sowing" sx={{ minHeight: 40, py: 0.5, textTransform: 'none' }} />
          <Tab icon={<BarChartIcon />} iconPosition="start" label={t('pages.calendar.seasonOverview.title')} value="season" data-testid="calendar-view-season" sx={{ minHeight: 40, py: 0.5, textTransform: 'none' }} />
        </Tabs>
      </Box>

      {/* Category filter chips — only relevant for month/list/phases views */}
      {viewMode !== 'sowing' && viewMode !== 'season' && (
        <>
          {fullScreen && (
            <Button
              size="small"
              startIcon={<FilterListIcon />}
              onClick={() => setFiltersExpanded((prev) => !prev)}
              sx={{ mb: 1 }}
              data-testid="calendar-category-filter-toggle"
            >
              {t('pages.calendar.categories')} ({selectedCategories.size}/{ALL_CATEGORIES.length})
            </Button>
          )}
          <Collapse in={filtersExpanded || !fullScreen}>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75, mb: 2 }} role="group" aria-label={t('pages.calendar.categories')}>
              {ALL_CATEGORIES.map((cat) => (
                <Chip
                  key={cat}
                  label={t(CATEGORY_I18N_KEYS[cat])}
                  size="small"
                  variant={selectedCategories.has(cat) ? 'filled' : 'outlined'}
                  onClick={() => toggleCategory(cat)}
                  data-testid={`category-filter-${cat}`}
                  sx={{
                    bgcolor: selectedCategories.has(cat) ? getEventCategoryColor(theme, cat) : 'transparent',
                    color: selectedCategories.has(cat)
                      ? readableTextOn(getEventCategoryColor(theme, cat))
                      : 'text.primary',
                    borderColor: getEventCategoryColor(theme, cat),
                    '&:hover': {
                      bgcolor: selectedCategories.has(cat) ? getEventCategoryColor(theme, cat) : `${getEventCategoryColor(theme, cat)}22`,
                    },
                  }}
                />
              ))}
            </Box>
          </Collapse>
        </>
      )}

      {/* Calendar content */}
      {viewMode === 'sowing' ? (
        sowingLoading ? (
          <LoadingSkeleton variant="table" />
        ) : (
          <SowingCalendarView
            entries={sowingEntries}
            frostConfig={sowingFrostConfig}
            year={sowingYear}
            favorites={sowingFavorites}
            onToggleFavorite={handleToggleSowingFavorite}
            showFavoritesOnly={showFavoritesOnly}
            siteKey={sites.find((s) => s.key === selectedSiteKey && isWeatherRelevantSiteType(s.type))?.key}
          />
        )
      ) : viewMode === 'season' ? (
        seasonLoading ? (
          <LoadingSkeleton variant="table" />
        ) : seasonOverview ? (
          <SeasonOverviewView
            months={seasonOverview.months}
            year={seasonOverview.year}
            onMonthClick={(month) => {
              setCurrentMonth(month - 1);
              setViewMode('month');
            }}
          />
        ) : null
      ) : viewMode === 'phases' ? (
        loading ? (
          <LoadingSkeleton variant="table" />
        ) : (
          <PhaseTimelineView events={events} year={currentYear} month={currentMonth} />
        )
      ) : loading ? (
        <LoadingSkeleton variant="table" />
      ) : (
        <Box sx={{ display: 'flex', gap: 2, alignItems: 'flex-start' }}>
          {/* Main content */}
          <Box sx={{ flex: 1, minWidth: 0 }}>
            {viewMode === 'month' ? (
              <Paper
                ref={monthGridRef}
                sx={{ overflow: 'hidden' }}
                role="grid"
                aria-label={`${t('pages.calendar.monthView')} ${formatMonthYear}`}
                data-testid="calendar-month-grid"
              >
                {/* Weekday headers */}
                <Box sx={{ display: 'flex', bgcolor: 'action.hover' }} role="row">
                  {weekdayHeaders.map((wh) => (
                    <Box
                      key={wh}
                      role="columnheader"
                      sx={{
                        flex: '1 0 calc(100% / 7)',
                        textAlign: 'center',
                        py: 0.75,
                      }}
                    >
                      <Typography variant="caption" sx={{ fontWeight: 'bold', color: 'text.secondary' }}>
                        {wh}
                      </Typography>
                    </Box>
                  ))}
                </Box>
                {/* Day cells */}
                {filteredEvents.length === 0 && !loading ? (
                  <Box sx={{ p: 4 }} role="rowgroup">
                    {renderMonthGrid()}
                  </Box>
                ) : (
                  renderMonthGrid()
                )}
              </Paper>
            ) : (
              renderListView()
            )}
          </Box>
          {/* Plant filter sidebar */}
          <Box sx={{ width: 280, flexShrink: 0, display: { xs: 'none', md: 'block' } }}>
            <PlantFilterTree
              events={events}
              checkedPlantKeys={effectiveCheckedKeys}
              onCheckedChange={setCheckedPlantKeys}
              expandedRuns={expandedRuns}
              onExpandedChange={setExpandedRuns}
            />
          </Box>
        </Box>
      )}

      {/* Event detail popover */}
      <Popover
        open={Boolean(popoverAnchor)}
        anchorEl={popoverAnchor}
        onClose={handleClosePopover}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        transformOrigin={{ vertical: 'top', horizontal: 'left' }}
        data-testid="event-popover"
      >
        {popoverEvent && (
          <Box sx={{ p: 2, maxWidth: '20rem' }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
              <Box
                sx={{
                  width: '0.75rem',
                  height: '0.75rem',
                  borderRadius: '50%',
                  bgcolor:
                    popoverEvent.color ||
                    getEventCategoryColor(theme, popoverEvent.category),
                  flexShrink: 0,
                }}
              />
              <Typography variant="subtitle1" sx={{ fontWeight: 'bold' }}>
                {popoverEvent.title}
              </Typography>
            </Box>
            <Chip
              size="small"
              label={t(
                CATEGORY_I18N_KEYS[popoverEvent.category as CalendarEventCategory] ?? 'pages.calendar.custom',
              )}
              sx={{
                bgcolor:
                  popoverEvent.color ||
                  getEventCategoryColor(theme, popoverEvent.category),
                color: readableTextOn(popoverEvent.color || getEventCategoryColor(theme, popoverEvent.category)),
                mb: 1,
              }}
            />
            {popoverEvent.start && (
              <Typography variant="body2" sx={{ color: 'text.secondary', mb: 0.5 }}>
                {formatEventDate(popoverEvent.start)}
                {!popoverEvent.all_day && ` ${formatEventTime(popoverEvent.start)}`}
                {popoverEvent.end && !popoverEvent.all_day && ` - ${formatEventTime(popoverEvent.end)}`}
              </Typography>
            )}
            {popoverEvent.description && (
              <Typography variant="body2" sx={{ mt: 1 }}>
                {popoverEvent.description}
              </Typography>
            )}
            {/* Phase-specific dosage hints for watering forecast events */}
            {popoverEvent.source === 'watering_forecast' && popoverEvent.metadata && (
              (() => {
                const meta = popoverEvent.metadata as Record<string, unknown>;
                const dosages = meta.dosages as Array<{ fertilizer_key: string; ml_per_liter: number; product_name?: string }> | undefined;
                const hasHints = meta.target_ec_ms != null || meta.target_ph != null || meta.volume_liters != null || (dosages && dosages.length > 0);
                if (!hasHints) return null;
                return (
                  <Box sx={{ mt: 1 }}>
                    <Divider sx={{ mb: 1 }} />
                    {meta.phase_name != null && (
                      <Chip
                        label={t(`enums.phaseName.${String(meta.phase_name)}`, { defaultValue: String(meta.phase_name) })}
                        size="small"
                        color="info"
                        variant="filled"
                        sx={{ mb: 0.75 }}
                      />
                    )}
                    <Box sx={{ display: 'flex', gap: 0.75, flexWrap: 'wrap', mb: 0.75 }}>
                      {meta.target_ec_ms != null && (
                        <Chip label={`EC ${meta.target_ec_ms} mS`} size="small" variant="outlined" />
                      )}
                      {meta.target_ph != null && (
                        <Chip label={`pH ${meta.target_ph}`} size="small" variant="outlined" />
                      )}
                      {meta.volume_liters != null && (
                        <Chip label={`${meta.volume_liters} L`} size="small" variant="outlined" />
                      )}
                    </Box>
                    {dosages && dosages.length > 0 && (
                      <Box sx={{ display: 'flex', gap: 0.5, flexWrap: 'wrap' }}>
                        {dosages.map((d) => (
                          <Chip
                            key={d.fertilizer_key}
                            label={`${d.product_name ?? d.fertilizer_key}: ${d.ml_per_liter} ml/L`}
                            size="small"
                            color="primary"
                            variant="outlined"
                          />
                        ))}
                      </Box>
                    )}
                  </Box>
                );
              })()
            )}
            {(() => {
              const link = getEventLink(popoverEvent);
              if (!link) return null;
              return (
                // A real link (#3047): it can be opened in a new tab; the router follows a plain click.
                <Button
                  component={RouterLink}
                  to={link}
                  size="small"
                  variant="text"
                  endIcon={<OpenInNewIcon sx={{ fontSize: '0.875rem' }} />}
                  onClick={closePopoverOnPlainClick}
                  sx={{ mt: 1, textTransform: 'none' }}
                >
                  {t('pages.calendar.goToDetail')}
                </Button>
              );
            })()}
            {popoverEvent.source === 'watering_forecast' && popoverEvent.plant_key && (
              <Button
                size="small"
                variant="contained"
                color="success"
                startIcon={<CheckCircleOutlineIcon />}
                disabled={confirmingWatering === popoverEvent.plant_key}
                onClick={() => handleConfirmWatering(popoverEvent.plant_key!)}
                sx={{ mt: 1, textTransform: 'none' }}
                data-testid="confirm-watering-btn"
              >
                {t('pages.calendar.confirmWatering')}
              </Button>
            )}
          </Box>
        )}
      </Popover>

      {/* Day detail popover */}
      <Popover
        open={Boolean(dayPopoverAnchor)}
        anchorEl={dayPopoverAnchor}
        onClose={handleCloseDayPopover}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
        transformOrigin={{ vertical: 'top', horizontal: 'center' }}
        data-testid="day-popover"
      >
        {dayPopoverDate && (
          <Box sx={{ p: 2, minWidth: '18rem', maxWidth: '24rem' }}>
            <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 'bold' }}>
              {formatDateWith(new Date(dayPopoverDate.year, dayPopoverDate.month, dayPopoverDate.day), { day: 'numeric', month: 'long', year: 'numeric' })}
            </Typography>
            <Divider sx={{ mb: 1 }} />
            {/* Phase transition events grouped by planting run */}
            {dayPopoverGrouped.runGroups.map((group) => (
              <Box key={group.runKey || '_ungrouped'} sx={{ mb: 1 }}>
                {group.runKey && (
                  // A real link (#3047): can be opened in a new tab, announced as a link. The router
                  // follows a plain click; that click also closes the popover, a modified one does not.
                  <Box
                    component={RouterLink}
                    to={getRunLink(group.runKey)}
                    onClick={closeDayPopoverOnPlainClick}
                    sx={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 0.5,
                      mb: 0.5,
                      color: 'inherit',
                      textDecoration: 'none',
                      '&:hover': { textDecoration: 'underline' },
                      '&:focus-visible': popoverLinkFocus,
                    }}
                  >
                    <Typography variant="caption" sx={{ fontWeight: 'bold', color: 'primary.main' }}>
                      {group.runName || group.runKey}
                    </Typography>
                    <OpenInNewIcon sx={{ fontSize: '0.75rem', color: 'primary.main' }} />
                  </Box>
                )}
                {group.events.map((ev) => {
                  const link = getEventLink(ev);
                  const evColor = ev.color || getEventCategoryColor(theme, ev.category);
                  const entrySx = {
                    display: 'flex',
                    alignItems: 'center',
                    gap: 0.75,
                    py: 0.5,
                    px: 0.75,
                    ml: group.runKey ? 1.5 : 0,
                    borderRadius: 1,
                    borderLeft: `3px solid ${evColor}`,
                    bgcolor: `${evColor}0A`,
                  };
                  const entryContent = (
                    <>
                      <Typography variant="body2" noWrap sx={{ flex: 1, color: link ? 'primary.main' : 'text.primary' }}>
                        {ev.title}
                      </Typography>
                      {link && <OpenInNewIcon sx={{ fontSize: '0.75rem', color: 'text.secondary', flexShrink: 0 }} />}
                    </>
                  );
                  // A linked entry is a real link (#3047); one without a target is plain text.
                  return link ? (
                    <Box
                      key={ev.id}
                      component={RouterLink}
                      to={link}
                      onClick={closeDayPopoverOnPlainClick}
                      sx={{
                        ...entrySx,
                        color: 'inherit',
                        textDecoration: 'none',
                        '&:hover': { bgcolor: 'action.hover' },
                        '&:focus-visible': popoverLinkFocus,
                      }}
                    >
                      {entryContent}
                    </Box>
                  ) : (
                    <Box key={ev.id} sx={entrySx}>
                      {entryContent}
                    </Box>
                  );
                })}
              </Box>
            ))}
            {/* Other (non-phase) events */}
            {dayPopoverGrouped.otherEvents.map((ev) => {
              const link = getEventLink(ev);
              const evColor = ev.color || getEventCategoryColor(theme, ev.category);
              const entrySx = {
                display: 'flex',
                alignItems: 'center',
                gap: 0.75,
                flex: 1,
                minWidth: 0,
                py: 0.5,
                px: 0.75,
                borderRadius: 1,
                cursor: 'pointer',
                '&:hover': { bgcolor: 'action.hover' },
                '&:focus-visible': popoverLinkFocus,
              };
              const entryContent = (
                <>
                  <Typography variant="body2" noWrap sx={{ flex: 1, color: link ? 'primary.main' : 'text.primary' }}>
                    {!ev.all_day && ev.start && (
                      <Typography component="span" variant="caption" sx={{ color: 'text.secondary', mr: 0.5 }}>
                        {formatEventTime(ev.start)}
                      </Typography>
                    )}
                    {ev.title}
                  </Typography>
                  <Chip
                    size="small"
                    label={t(CATEGORY_I18N_KEYS[ev.category as CalendarEventCategory] ?? 'pages.calendar.custom')}
                    sx={{
                      bgcolor: evColor,
                      color: readableTextOn(evColor),
                      height: 18,
                      fontSize: '0.6rem',
                      flexShrink: 0,
                      '& .MuiChip-label': { px: 0.75 },
                    }}
                  />
                  {link && <OpenInNewIcon sx={{ fontSize: '0.75rem', color: 'text.secondary', flexShrink: 0 }} />}
                </>
              );
              return (
                <Box
                  key={ev.id}
                  sx={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 0.5,
                    borderRadius: 1,
                    borderLeft: `3px solid ${evColor}`,
                    bgcolor: `${evColor}0A`,
                    mb: 0.5,
                  }}
                >
                  {/* A linked event is a real link (#3047); one without a target opens its detail
                      popover. The confirm button is a sibling, never nested in either. */}
                  {link ? (
                    <Box
                      component={RouterLink}
                      to={link}
                      onClick={closeDayPopoverOnPlainClick}
                      sx={{ ...entrySx, color: 'inherit', textDecoration: 'none' }}
                    >
                      {entryContent}
                    </Box>
                  ) : (
                    <Box
                      role="button"
                      tabIndex={0}
                      onClick={(e) => {
                        handleCloseDayPopover();
                        handleEventClick(e, ev);
                      }}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          handleCloseDayPopover();
                          handleEventClick(e as unknown as React.MouseEvent<HTMLElement>, ev);
                        }
                      }}
                      sx={entrySx}
                    >
                      {entryContent}
                    </Box>
                  )}
                  {ev.source === 'watering_forecast' && ev.plant_key && (
                    <Tooltip title={t('pages.calendar.confirmWatering')} arrow>
                      <IconButton
                        size="small"
                        color="success"
                        disabled={confirmingWatering === ev.plant_key}
                        onClick={() => handleConfirmWatering(ev.plant_key!)}
                        aria-label={t('pages.calendar.confirmWatering')}
                        data-testid={`day-confirm-watering-${ev.plant_key}`}
                        sx={{ flexShrink: 0, p: 0.25 }}
                      >
                        <CheckCircleOutlineIcon sx={{ fontSize: '1rem' }} />
                      </IconButton>
                    </Tooltip>
                  )}
                </Box>
              );
            })}
          </Box>
        )}
      </Popover>

      {/* iCal Feeds section */}
      <Box sx={{ mt: 3 }}>
        <Button
          onClick={() => setFeedsSectionOpen((p) => !p)}
          startIcon={<RssFeedIcon />}
          endIcon={feedsSectionOpen ? <ExpandLessIcon /> : <ExpandMoreIcon />}
          variant="text"
          data-testid="feeds-toggle"
        >
          {t('pages.calendar.feeds')}
        </Button>
        <Collapse in={feedsSectionOpen}>
          <Paper sx={{ mt: 1, p: 2 }}>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 1 }}>
              <Typography variant="subtitle1">{t('pages.calendar.feeds')}</Typography>
              <Button
                startIcon={<AddIcon />}
                size="small"
                variant="contained"
                onClick={() => setCreateFeedDialogOpen(true)}
                data-testid="create-feed-btn"
              >
                {t('pages.calendar.createFeed')}
              </Button>
            </Box>
            {feedsLoading ? (
              <LoadingSkeleton variant="card" />
            ) : feeds.length === 0 ? (
              <EmptyState
                illustration={kamiCalendar}
                message={t('pages.calendar.noEvents')}
                actionLabel={t('pages.calendar.createFeed')}
                onAction={() => setCreateFeedDialogOpen(true)}
              />
            ) : (
              <List dense>{feeds.map(renderFeedItem)}</List>
            )}
          </Paper>
        </Collapse>
      </Box>

      {/* Create feed dialog */}
      <Dialog fullScreen={fullScreen} open={createFeedDialogOpen}
        onClose={() => {
          if (!creatingFeed) setCreateFeedDialogOpen(false);
        }}
        maxWidth="sm"
        fullWidth
        data-testid="create-feed-dialog"
        aria-labelledby="create-feed-dialog-title"
      >
        <DialogTitle id="create-feed-dialog-title">{t('pages.calendar.createFeed')}</DialogTitle>
        <DialogContent>
          <TextField
            autoFocus
            margin="dense"
            label={t('pages.calendar.feedName')}
            fullWidth
            value={newFeedName}
            onChange={(e) => setNewFeedName(e.target.value)}
            data-testid="feed-name-input"
          />
        </DialogContent>
        <DialogActions>
          <Button
            onClick={() => setCreateFeedDialogOpen(false)}
            disabled={creatingFeed}
            data-testid="feed-cancel-btn"
          >
            {t('common.cancel')}
          </Button>
          <Button
            onClick={handleCreateFeed}
            variant="contained"
            disabled={!newFeedName.trim() || creatingFeed}
            data-testid="feed-save-btn"
          >
            {t('common.create')}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Rotate feed token confirm dialog (#2171) */}
      <ConfirmDialog
        open={rotateFeed !== null}
        title={t('pages.calendar.regenerateToken')}
        message={t('pages.calendar.regenerateConfirm', { name: rotateFeed?.name ?? '' })}
        confirmLabel={t('pages.calendar.regenerateToken')}
        onConfirm={handleRegenerateToken}
        onCancel={() => setRotateFeed(null)}
        destructive
        loading={rotatingFeed}
      />

      {/* One-time display of a new subscription URL (#2171) */}
      <CalendarFeedUrlDialog
        feedName={issuedFeedUrl?.name ?? null}
        url={issuedFeedUrl?.url ?? null}
        onCopy={handleCopyUrl}
        onClose={() => setIssuedFeedUrl(null)}
      />

      {/* Delete feed confirm dialog */}
      <ConfirmDialog
        open={Boolean(deleteFeedKey)}
        title={t('pages.calendar.deleteFeed')}
        message={t('common.deleteConfirm', { name: deleteFeedName })}
        onConfirm={handleDeleteFeed}
        onCancel={() => {
          setDeleteFeedKey(null);
          setDeleteFeedName('');
        }}
        destructive
        loading={deletingFeed}
      />
    </Box>
  );
}
