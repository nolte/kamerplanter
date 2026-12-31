import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import HistoryIcon from '@mui/icons-material/History';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import { ApiError, errorKey } from '@/api/errors';
import { previewTimelineBackfill, startTimelineBackfill } from '@/api/endpoints/plantTimeline';
import type { TimelineBackfillPreview } from '@/api/types';

interface TimelineBackfillProps {
  plantInstanceKey: string;
  /** Read the timeline again. */
  onRefresh: () => void;
}

interface Notice {
  severity: 'info' | 'success' | 'warning' | 'error';
  messageKey: string;
  count?: number;
  /** The list may have grown since. */
  canRefresh?: boolean;
}

/** Not in the shared error map: that one is part of the first page load, these texts are only ever shown here. */
function noticeOf(err: unknown): Notice {
  if (err instanceof ApiError) {
    if (err.errorCode === 'timeline.backfill_running')
      return { severity: 'info', messageKey: 'pages.plantTimeline.backfill.running', canRefresh: true };
    if (err.statusCode === 429) return { severity: 'warning', messageKey: 'pages.plantTimeline.backfill.tooMany' };
    if (err.errorCode === 'timeline.backfill_unavailable')
      return { severity: 'error', messageKey: 'pages.plantTimeline.backfill.unavailable' };
  }
  return { severity: 'error', messageKey: errorKey(err, 'pages.plantTimeline.backfill.unavailable') };
}

/**
 * REQ-055 PS-EVT-006 (F-26) — add what happened before the timeline existed. Asks the server first how many entries
 * that would be; nothing is written before the count was confirmed. For growers and leads.
 */
export default function TimelineBackfill({ plantInstanceKey, onRefresh }: TimelineBackfillProps) {
  const { t } = useTranslation();
  const [preview, setPreview] = useState<TimelineBackfillPreview | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);

  const count = async () => {
    setBusy(true);
    setNotice(null);
    try {
      const counted = await previewTimelineBackfill(plantInstanceKey);
      setPreview(counted);
      if (counted.total > 0) setOpen(true);
      else if (counted.left_out > 0)
        setNotice({
          severity: 'info',
          messageKey: 'pages.plantTimeline.backfill.onlyLeftOut',
          count: counted.left_out,
        });
      else setNotice({ severity: 'success', messageKey: 'pages.plantTimeline.backfill.nothing' });
    } catch (err) {
      setNotice(noticeOf(err));
    } finally {
      setBusy(false);
    }
  };

  const start = async () => {
    setBusy(true);
    try {
      await startTimelineBackfill(plantInstanceKey);
      setNotice({ severity: 'info', messageKey: 'pages.plantTimeline.backfill.started', canRefresh: true });
    } catch (err) {
      setNotice(noticeOf(err));
    } finally {
      setBusy(false);
      setOpen(false);
    }
  };

  const message = preview
    ? [
        t('pages.plantTimeline.backfill.confirm', { count: preview.total }),
        ...(preview.left_out > 0
          ? [t('pages.plantTimeline.backfill.leftOut', { count: preview.left_out })]
          : []),
      ].join('\n\n')
    : '';

  return (
    <Box sx={{ mb: 2 }}>
      <Button
        startIcon={<HistoryIcon />}
        onClick={() => void count()}
        loading={busy && !open}
        loadingPosition="start"
        sx={{ minHeight: 44 }}
        data-testid="timeline-backfill"
      >
        {t('pages.plantTimeline.backfill.action')}
      </Button>
      <Box role="status">
        {notice && (
          <Alert
            severity={notice.severity}
            // The box around it announces it once.
            role="presentation"
            sx={{ mt: 1 }}
            data-testid="timeline-backfill-notice"
            action={
              notice.canRefresh && (
                <Button
                  color="inherit"
                  onClick={() => {
                    setNotice(null);
                    onRefresh();
                  }}
                  sx={{ minHeight: 44 }}
                  data-testid="timeline-backfill-refresh"
                >
                  {t('pages.plantTimeline.backfill.refresh')}
                </Button>
              )
            }
          >
            {t(notice.messageKey, { count: notice.count })}
          </Alert>
        )}
      </Box>
      <ConfirmDialog
        open={open}
        title={t('pages.plantTimeline.backfill.confirmTitle')}
        message={message}
        confirmLabel={t('pages.plantTimeline.backfill.start')}
        onConfirm={() => void start()}
        onCancel={() => setOpen(false)}
        loading={busy}
      />
    </Box>
  );
}
