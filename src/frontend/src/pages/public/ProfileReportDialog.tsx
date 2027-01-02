import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { zodResolver } from '@hookform/resolvers/zod';
import { isAxiosError } from 'axios';
import { z } from 'zod';
import Alert from '@mui/material/Alert';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import Typography from '@mui/material/Typography';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import { reportPublicPlant } from '@/api/endpoints/publicPlants';
import { PROFILE_REPORT_REASONS, type ProfileReportReason } from '@/api/types';
import Form from '@/components/form/Form';
import FormActions from '@/components/form/FormActions';
import FormDialog from '@/components/form/FormDialog';
import FormSelectField from '@/components/form/FormSelectField';
import FormTextField from '@/components/form/FormTextField';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import { useDialogForm } from '@/hooks/useDialogForm';

/** The server's limit (`REPORT_MESSAGE_MAX_LENGTH`). */
const MESSAGE_MAX = 1000;

interface FormData {
  reason: ProfileReportReason;
  message: string;
}

interface ProfileReportDialogProps {
  address: string;
  onClose: () => void;
  onSent: () => void;
}

function messageKeyOf(error: unknown): 'tooMany' | 'unavailable' | 'failed' {
  const status = isAxiosError(error) ? error.response?.status : undefined;
  if (status === 429) return 'tooMany';
  return status === 503 ? 'unavailable' : 'failed';
}

/** Tells the operator about a profile (F-42, PS-SOC-064). It asks nothing about the person who reports. */
export default function ProfileReportDialog({
  address,
  onClose,
  onSent,
}: ProfileReportDialogProps) {
  const { t } = useTranslation();
  const fullScreen = useMediaQuery(useTheme().breakpoints.down('sm'));
  const [sending, setSending] = useState(false);
  const [failure, setFailure] = useState<'tooMany' | 'unavailable' | 'failed' | null>(null);
  const schema = useMemo(
    () =>
      z.object({
        reason: z.enum(PROFILE_REPORT_REASONS, { error: t('validation.required') }),
        message: z.string().trim().max(MESSAGE_MAX),
      }),
    [t],
  );
  const {
    control,
    handleSubmit,
    formState: { isDirty },
  } = useDialogForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: { message: '' },
  });

  const onSubmit = async (report: FormData) => {
    setSending(true);
    setFailure(null);
    try {
      await reportPublicPlant(address, report);
      onSent();
    } catch (error) {
      setFailure(messageKeyOf(error));
      setSending(false);
    }
  };

  return (
    <FormDialog
      control={control}
      open
      onClose={sending ? undefined : onClose}
      fullScreen={fullScreen}
      maxWidth="sm"
      fullWidth
      aria-labelledby="public-report-title"
      data-testid="public-report-dialog"
    >
      <UnsavedChangesGuard dirty={isDirty} />
      <DialogTitle id="public-report-title">{t('pages.publicProfile.report.title')}</DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t('pages.publicProfile.report.intro')}
        </Typography>
        <Form onSubmit={handleSubmit(onSubmit)}>
          <FormSelectField
            name="reason"
            control={control}
            label={t('pages.publicProfile.report.reason')}
            options={PROFILE_REPORT_REASONS.map((value) => ({
              value,
              label: t(`enums.profileReportReason.${value}`),
            }))}
            required
            disabled={sending}
          />
          <FormTextField
            name="message"
            control={control}
            label={t('pages.publicProfile.report.message')}
            helperText={t('pages.publicProfile.report.messageHelper', { max: MESSAGE_MAX })}
            multiline
            minRows={4}
            maxRows={10}
            disabled={sending}
          />
          {failure && (
            <Alert severity="error" sx={{ mt: 2 }} data-testid="public-report-error">
              {t(`pages.publicProfile.report.${failure}`)}
            </Alert>
          )}
          <FormActions
            onCancel={onClose}
            loading={sending}
            saveLabel={t('pages.publicProfile.report.submit')}
          />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}
