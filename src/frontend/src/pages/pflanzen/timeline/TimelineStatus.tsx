import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Typography from '@mui/material/Typography';
import LockIcon from '@mui/icons-material/Lock';
import VisibilityIcon from '@mui/icons-material/Visibility';
import type { PlantTimelineEvent } from '@/api/types';

interface TimelineStatusProps {
  event: PlantTimelineEvent;
  /** What and when, for the name of the button. */
  what: string;
  /** Opens the choice; absent without a profile and for those who only read. */
  onChoose?: (event: PlantTimelineEvent) => void;
}

/** Whether others see an event on the plant's profile, and if it was released all the same, why they do not (F-44). */
export default function TimelineStatus({ event, what, onChoose }: TimelineStatusProps) {
  const { t } = useTranslation();
  const isShown = event.effective_visibility === 'public';
  const status = t(`pages.plantTimeline.${isShown ? 'shown' : 'notShown'}`);
  const Icon = isShown ? VisibilityIcon : LockIcon;
  const testId = `timeline-status-${event.key}`;
  return (
    <>
      {onChoose ? (
        <Button
          size="small"
          startIcon={<Icon aria-hidden />}
          onClick={() => onChoose(event)}
          aria-label={`${status}, ${t('pages.plantTimeline.visibility.change')}: ${what}`}
          aria-haspopup="dialog"
          sx={{ minHeight: 48, px: 0.5, textTransform: 'none' }}
          data-testid={testId}
        >
          {status}
        </Button>
      ) : (
        <Box
          component="span"
          sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5 }}
          data-testid={testId}
        >
          <Icon fontSize="small" aria-hidden />
          <Typography component="span" variant="caption">
            {status}
          </Typography>
        </Box>
      )}
      {(onChoose || event.hidden_because) && (
        <Typography variant="caption" data-testid={`timeline-why-${event.key}`}>
          {[
            event.hidden_because && t(`pages.plantTimeline.hiddenBecause.${event.hidden_because}`),
            onChoose &&
              t(
                `pages.plantTimeline.visibility.${event.visibility_set_by_hand ? 'byHand' : 'byRule'}`,
              ),
          ]
            .filter(Boolean)
            .join(' ')}
        </Typography>
      )}
    </>
  );
}
