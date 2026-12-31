import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import { visuallyHidden } from '@mui/utils';
import LockIcon from '@mui/icons-material/Lock';
import type { PlantTimelineEvent } from '@/api/types';
import { formatEventTime, formatRelativeTime } from '@/utils/relativeTime';
import { eventDetails, eventOriginText, eventSourceLink, eventText, type TimelineGroup } from './timelineEvents';
import { EVENT_ICONS, ORIGIN_ICONS } from './timelineIcons';

/** A card longer than this shows the newest ones and a button for the rest. */
const SHOWN_IN_GROUP = 3;

/** One event: what, when, from whom, who may see it, and the way to its record (PS-UX-010). */
function TimelineRow({ event, withIcon }: { event: PlantTimelineEvent; withIcon: boolean }) {
  const { t } = useTranslation();
  const EventIcon = EVENT_ICONS[event.event_type];
  const OriginIcon = ORIGIN_ICONS[event.origin];
  const details = eventDetails(t, event);
  const link = eventSourceLink(event);
  const text = eventText(t, event);
  const absolute = formatEventTime(event.occurred_at);
  const originHint =
    event.origin === 'unknown'
      ? t('pages.plantTimeline.originUnknownHint')
      : t('pages.plantTimeline.origin', { origin: t(`enums.eventOrigin.${event.origin}`) });
  const whoSees = t('pages.plantTimeline.whoSees', { who: t(`enums.eventVisibility.${event.visibility}`) });

  return (
    <Box
      component="li"
      data-testid={`timeline-item-${event.key}`}
      sx={{ display: 'flex', gap: 1.5, py: 1, minWidth: 0 }}
    >
      {withIcon && (
        <EventIcon
          color="action"
          aria-hidden
          sx={{ mt: 0.25 }}
          data-testid={`timeline-type-icon-${event.event_type}`}
        />
      )}
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', columnGap: 1, alignItems: 'baseline' }}>
          <Typography variant="body1" sx={{ fontWeight: 500, overflowWrap: 'anywhere' }}>
            {text}
          </Typography>
          <Tooltip title={absolute} describeChild>
            <Typography
              component="time"
              variant="body2"
              color="text.secondary"
              dateTime={event.occurred_at}
              // The exact time is only in the tooltip, so the keyboard has to reach it.
              tabIndex={0}
              data-testid={`timeline-time-${event.key}`}
            >
              {formatRelativeTime(event.occurred_at)}
              <Box component="span" sx={visuallyHidden}>{` (${absolute})`}</Box>
            </Typography>
          </Tooltip>
        </Box>
        {details.length > 0 && (
          <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>
            {details.join(' · ')}
          </Typography>
        )}
        <Box
          sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 2, color: 'text.secondary' }}
        >
          <Tooltip title={originHint} describeChild>
            <Box
              component="span"
              sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5 }}
              data-testid={`timeline-origin-${event.key}`}
            >
              <OriginIcon fontSize="small" aria-hidden />
              <Typography component="span" variant="caption" sx={{ overflowWrap: 'anywhere' }}>
                {eventOriginText(t, event)}
              </Typography>
            </Box>
          </Tooltip>
          {/* Nothing is ever shown outside the garden before the plant profile (R-24) exists. */}
          <Tooltip title={whoSees} describeChild>
            <Box
              component="span"
              sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5 }}
              data-testid={`timeline-status-${event.key}`}
            >
              <LockIcon fontSize="small" aria-hidden />
              <Typography component="span" variant="caption">
                {t('pages.plantTimeline.notShown')}
                <Box component="span" sx={visuallyHidden}>{` (${whoSees})`}</Box>
              </Typography>
            </Box>
          </Tooltip>
          {link && (
            <Button
              component={RouterLink}
              to={link.to}
              size="small"
              aria-label={`${t(link.labelKey)}: ${text}, ${absolute}`}
              sx={{ minHeight: 44, px: 0.5 }}
              data-testid={`timeline-source-${event.key}`}
            >
              {t(link.labelKey)}
            </Button>
          )}
        </Box>
      </Box>
    </Box>
  );
}

/** The card of one event, or of several of a kind within 24 hours (PS-EVT-004). */
export default function TimelineItem({ group }: { group: TimelineGroup }) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const listId = useId();
  const { events, type } = group;
  const isGroup = events.length > 1;
  const shown = expanded ? events : events.slice(0, SHOWN_IN_GROUP);
  const hidden = events.length - SHOWN_IN_GROUP;
  const GroupIcon = EVENT_ICONS[type];

  return (
    <Card
      component="li"
      variant="outlined"
      sx={{ mb: 1.5, listStyle: 'none' }}
      data-testid={isGroup ? `timeline-group-${events[0].key}` : `timeline-card-${events[0].key}`}
    >
      <CardContent sx={{ py: 1, '&:last-child': { pb: 1 } }}>
        {isGroup && (
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, pt: 0.5 }}>
            <GroupIcon color="action" aria-hidden data-testid={`timeline-type-icon-${type}`} />
            <Typography component="h3" variant="subtitle2">
              {t('pages.plantTimeline.groupTitle', {
                number: events.length,
                type: t(`enums.plantEventType.${type}`),
              })}
            </Typography>
          </Box>
        )}
        <Box component="ul" id={listId} sx={{ m: 0, p: 0, listStyle: 'none', pl: isGroup ? { sm: 4.5 } : 0 }}>
          {shown.map((event) => (
            <TimelineRow key={event.key} event={event} withIcon={!isGroup} />
          ))}
        </Box>
        {hidden > 0 && (
          <Button
            onClick={() => setExpanded((open) => !open)}
            aria-expanded={expanded}
            aria-controls={listId}
            sx={{ minHeight: 44 }}
            data-testid={`timeline-group-toggle-${events[0].key}`}
          >
            {expanded
              ? t('pages.plantTimeline.showLess')
              : t('pages.plantTimeline.showAll', { count: hidden })}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
