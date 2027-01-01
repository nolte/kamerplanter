import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import FormDialog from '@/components/form/FormDialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import Alert from '@mui/material/Alert';
import Typography from '@mui/material/Typography';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useFormFieldViolations } from '@/hooks/useFieldViolations';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Form from '@/components/form/Form';
import FormNumberField from '@/components/form/FormNumberField';
import FormRow from '@/components/form/FormRow';
import FormActions from '@/components/form/FormActions';
import HelpTooltip from '@/components/common/HelpTooltip';
import { useNotification } from '@/hooks/useNotification';
import type { ClientEventIds } from '@/hooks/useClientEventIds';
import { useRunWateringError } from '@/hooks/useRunWateringError';
import { confirmWatering } from '@/api/endpoints/wateringConfirm';
import type { WateringConfirmResponse } from '@/api/types';

const schema = z.object({
  measured_ec: z.number().min(0).max(20).nullable(),
  measured_ph: z.number().min(0).max(14).nullable(),
  volume_liters: z.number().min(0).max(10000).nullable(),
});

type FormData = z.infer<typeof schema>;

/** The values as they are sent, and the form of values that were sent before. */
const sentValues = (data: FormData) => ({
  measured_ec: data.measured_ec ?? undefined,
  measured_ph: data.measured_ph ?? undefined,
  volume_liters: data.volume_liters ?? undefined,
});
const EMPTY: FormData = { measured_ec: null, measured_ph: null, volume_liters: null };

interface Props {
  open: boolean;
  onClose: () => void;
  runKey: string;
  taskKey: string;
  channelId?: string;
  onConfirmed: () => void;
  /** The ids of the run's waterings; they outlive the dialog, `entry` names this one (#3493). */
  eventIds: ClientEventIds;
  entry: string;
  /** Pre-calculated suggested volume in liters. */
  suggestedVolumeLiters?: number;
  /** Human-readable explanation of how the volume was calculated. */
  volumeHint?: string;
}

export default function WateringConfirmDialog({
  open,
  onClose,
  runKey,
  taskKey,
  channelId,
  onConfirmed,
  eventIds,
  entry,
  suggestedVolumeLiters,
  volumeHint,
}: Props) {
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useRunWateringError();
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<WateringConfirmResponse | null>(null);
  /** The answer to the last confirmation was lost: this is still about that watering. */
  const [unresolved, setUnresolved] = useState(false);

  const { control, handleSubmit, reset } = useDialogForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: {
      measured_ec: null,
      measured_ph: null,
      volume_liters: suggestedVolumeLiters ?? null,
    },
  });
  const applyFieldViolation = useFormFieldViolations(control);

  // Begin with the suggested volume, or with the values of a watering whose answer was lost
  const begin = useCallback(() => {
    const sent = eventIds.unresolved(entry);
    reset(sent === null ? { ...EMPTY, volume_liters: suggestedVolumeLiters ?? null } : { ...EMPTY, ...JSON.parse(sent) });
    setResult(null);
    setUnresolved(sent !== null);
  }, [eventIds, entry, suggestedVolumeLiters, reset]);

  useEffect(() => {
    if (open) begin();
  }, [open, begin]);

  const handleNewWatering = () => {
    eventIds.done(entry);
    begin();
  };

  const handleClose = () => {
    reset();
    setResult(null);
    onClose();
  };

  const onSubmit = async (data: FormData) => {
    const values = sentValues(data);
    const lostBefore = eventIds.unresolved(entry) !== null;
    try {
      setSaving(true);
      const response = await confirmWatering({
        run_key: runKey,
        task_key: taskKey,
        channel_id: channelId,
        ...values,
        client_event_id: eventIds.idFor(entry, JSON.stringify(values)),
      });
      eventIds.done(entry);
      setUnresolved(false);
      setResult(response);
      notification.success(t('pages.wateringSchedule.confirm'));
      onConfirmed();
    } catch (err) {
      eventIds.failed(entry, err);
      setUnresolved(eventIds.unresolved(entry) !== null);
      handleError(err, lostBefore, applyFieldViolation);
    } finally {
      setSaving(false);
    }
  };

  return (
    <FormDialog control={control} fullScreen={fullScreen} open={open}
      onClose={saving ? undefined : handleClose}
      maxWidth="sm"
      fullWidth
      data-testid="watering-confirm-dialog"
      aria-labelledby="watering-confirm-dialog-title">
      <DialogTitle id="watering-confirm-dialog-title">{t('pages.wateringSchedule.confirm')}</DialogTitle>
      <DialogContent>
        {result ? (
          <Box sx={{ py: 2 }}>
            <Alert severity="success" sx={{ mb: 2 }}>
              {t('pages.wateringSchedule.feedingEventsCreated', {
                count: result.feeding_events_created,
              })}
            </Alert>
            <Typography variant="body2" color="text.secondary">
              {t('pages.wateringSchedule.wateringEventKey')}: {result.watering_event_key}
            </Typography>
            {result.warnings.length > 0 && (
              <Box sx={{ mt: 2 }}>
                {result.warnings.map((warning, index) => (
                  <Alert key={index} severity="warning" sx={{ mb: 0.5 }}>
                    {JSON.stringify(warning)}
                  </Alert>
                ))}
              </Box>
            )}
            <Box sx={{ mt: 2, display: 'flex', justifyContent: 'flex-end' }}>
              <FormActions
                onCancel={handleClose}
                saveLabel={t('common.close')}
                loading={false}
              />
            </Box>
          </Box>
        ) : (
          <Form onSubmit={handleSubmit(onSubmit)}>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t('pages.wateringSchedule.confirmDescription')}
            </Typography>
            {unresolved && (
              <Alert
                severity="warning"
                sx={{ mb: 2 }}
                data-testid="watering-confirm-unresolved"
                action={
                  <Button color="inherit" size="small" onClick={handleNewWatering} disabled={saving} data-testid="watering-confirm-new-button">
                    {t('pages.wateringSchedule.confirmNew')}
                  </Button>
                }
              >
                {t('pages.wateringSchedule.confirmUnresolved')}
              </Alert>
            )}
            <FormRow>
              <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.5, flex: 1 }}>
                <FormNumberField
                  name="measured_ec"
                  control={control}
                  label={t('pages.wateringSchedule.measuredEc')}
                  min={0}
                  max={20}
                  helperText={t('pages.wateringSchedule.measuredEcHelper')}
                  suffix="mS/cm"
                  autoFocus
                />
                <HelpTooltip term="ec" iconOnly />
              </Box>
              <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.5, flex: 1 }}>
                <FormNumberField
                  name="measured_ph"
                  control={control}
                  label={t('pages.wateringSchedule.measuredPh')}
                  min={0}
                  max={14}
                  helperText={t('pages.wateringSchedule.measuredPhHelper')}
                />
                <HelpTooltip term="ph" iconOnly />
              </Box>
            </FormRow>
            <FormNumberField
              name="volume_liters"
              control={control}
              label={t('pages.wateringSchedule.volumeLiters')}
              min={0}
              max={10000}
              helperText={volumeHint ?? t('common.optional')}
              suffix="L"
            />
            <FormActions
              onCancel={handleClose}
              loading={saving}
              saveLabel={t('pages.wateringSchedule.confirm')}
            />
          </Form>
        )}
      </DialogContent>
    </FormDialog>
  );
}
