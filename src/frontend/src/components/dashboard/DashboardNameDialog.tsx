import { zodResolver } from '@hookform/resolvers/zod';
import { Controller } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import FormControl from '@mui/material/FormControl';
import FormControlLabel from '@mui/material/FormControlLabel';
import FormLabel from '@mui/material/FormLabel';
import Radio from '@mui/material/Radio';
import RadioGroup from '@mui/material/RadioGroup';
import Typography from '@mui/material/Typography';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import Form from '@/components/form/Form';
import FormActions from '@/components/form/FormActions';
import FormDialog from '@/components/form/FormDialog';
import FormTextField from '@/components/form/FormTextField';
import { DASHBOARD_STARTS, type DashboardStart } from '@/config/dashboardStarts';
import { useDialogForm } from '@/hooks/useDialogForm';
import { MAX_DASHBOARD_NAME_LENGTH } from '@/lib/dashboardAddress';

const START_KEYS = DASHBOARD_STARTS.map(({ key }) => key) as [DashboardStart, ...DashboardStart[]];

const schema = z.object({
  name: z.string().trim().min(1).max(MAX_DASHBOARD_NAME_LENGTH),
  start: z.enum(START_KEYS),
});

type FormData = z.infer<typeof schema>;

/** REQ-045 §3.10 — the name of a dashboard or view, and for a new one what it begins with. */
export default function DashboardNameDialog({
  title,
  name,
  withStart,
  saving,
  onSubmit,
  onClose,
}: {
  title: string;
  /** What the field starts with. */
  name: string;
  withStart: boolean;
  saving: boolean;
  onSubmit: (name: string, start: DashboardStart) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { control, handleSubmit } = useDialogForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: { name, start: START_KEYS[0] },
  });

  return (
    <FormDialog
      control={control}
      open
      onClose={saving ? undefined : onClose}
      fullScreen={fullScreen}
      fullWidth
      maxWidth="xs"
      aria-labelledby="dashboard-name-dialog-title"
      data-testid="dashboard-name-dialog"
    >
      <DialogTitle id="dashboard-name-dialog-title">{title}</DialogTitle>
      <DialogContent>
        <Form onSubmit={handleSubmit((data) => onSubmit(data.name, data.start))}>
          <FormTextField name="name" control={control} label={t('common.name')} required autoFocus />
          {withStart && (
            <Controller
              name="start"
              control={control}
              render={({ field }) => (
                <FormControl sx={{ mt: 1 }}>
                  <FormLabel id="dashboard-start-label">{t('dashboard.views.startsWith')}</FormLabel>
                  <RadioGroup {...field} aria-labelledby="dashboard-start-label">
                    {DASHBOARD_STARTS.map(({ key }) => (
                      <FormControlLabel
                        key={key}
                        value={key}
                        control={<Radio slotProps={{ input: { 'aria-describedby': `dashboard-start-${key}` } }} />}
                        sx={{ minHeight: 48, alignItems: 'flex-start', py: 0.5 }}
                        data-testid={`dashboard-start-${key}`}
                        disableTypography
                        label={
                          <span>
                            <Typography component="span" sx={{ display: 'block', pt: 1 }}>
                              {t(`dashboard.views.starts.${key}.label`)}
                            </Typography>
                            <Typography
                              component="span"
                              variant="body2"
                              color="text.secondary"
                              id={`dashboard-start-${key}`}
                            >
                              {t(`dashboard.views.starts.${key}.description`)}
                            </Typography>
                          </span>
                        }
                      />
                    ))}
                  </RadioGroup>
                </FormControl>
              )}
            />
          )}
          <FormActions
            onCancel={onClose}
            loading={saving}
            saveLabel={withStart ? t('common.create') : t('common.save')}
          />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}
