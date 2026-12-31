import { Fragment } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { Controller } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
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
import OptionsLoadError from '@/components/common/OptionsLoadError';
import Form from '@/components/form/Form';
import FormActions from '@/components/form/FormActions';
import FormDialog from '@/components/form/FormDialog';
import FormTextField from '@/components/form/FormTextField';
import { DASHBOARD_STARTS, type DashboardStart } from '@/config/dashboardStarts';
import { DASHBOARD_TEMPLATES, type LeftOutWidget } from '@/config/dashboardTemplates';
import { widgetLabelKey } from '@/config/dashboardWidgetCatalog';
import type { CatalogueStatus } from '@/hooks/useCatalogue';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useRetryFocus } from '@/hooks/useRetryFocus';
import { MAX_DASHBOARD_NAME_LENGTH } from '@/lib/dashboardAddress';

const START_KEYS = [...DASHBOARD_STARTS, ...DASHBOARD_TEMPLATES].map(({ key }) => key) as [
  DashboardStart,
  ...DashboardStart[],
];

const schema = z.object({
  name: z.string().trim().min(1).max(MAX_DASHBOARD_NAME_LENGTH),
  start: z.enum(START_KEYS),
});

const isTemplate = (start: DashboardStart) => DASHBOARD_TEMPLATES.some(({ key }) => key === start);
/** The radio button of a start. */
const radioId = (start: DashboardStart) => `dashboard-start-${start}-radio`;

type FormData = z.infer<typeof schema>;

/** REQ-045 §3.10 — the name of a dashboard or view, and for a new one what it begins with. */
export default function DashboardNameDialog({
  title,
  name,
  withStart,
  templates,
  saving,
  onSubmit,
  onClose,
}: {
  title: string;
  /** What the field starts with. */
  name: string;
  withStart: boolean;
  /** Offers the templates too (REQ-045 §3.11). */
  templates?: {
    suggestedName: (start: DashboardStart) => string;
    leftOut: (start: DashboardStart) => LeftOutWidget[];
    /** Whether it is known which widgets there are. Until then no template can be chosen. */
    status: CatalogueStatus;
    onRetry: () => void;
  };
  saving: boolean;
  onSubmit: (name: string, start: DashboardStart) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { control, handleSubmit, setValue, formState, watch } = useDialogForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: { name, start: START_KEYS[0] },
  });
  // Read while rendering: the form tracks it only then.
  const nameEntered = Boolean(formState.dirtyFields.name);
  const templatesReady = templates?.status === 'ready';
  const { attachRegion, beginRetry, failureId } = useRetryFocus(
    templates?.status ?? 'ready',
    radioId(DASHBOARD_TEMPLATES[0].key),
  );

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
                  <RadioGroup
                    {...field}
                    onChange={(event) => {
                      field.onChange(event);
                      // The name follows the choice until the user writes one.
                      if (templates && !nameEntered) {
                        setValue('name', templates.suggestedName(event.target.value as DashboardStart));
                      }
                    }}
                    aria-labelledby="dashboard-start-label"
                  >
                    {DASHBOARD_STARTS.map(({ key }) => (
                      <StartOption key={key} start={key} />
                    ))}
                    {templates && (
                      <Box ref={attachRegion} role="group" aria-labelledby="dashboard-templates-label">
                        <Typography id="dashboard-templates-label" variant="subtitle2" component="h3" sx={{ mt: 1 }}>
                          {t('dashboard.views.templates.title')}
                        </Typography>
                        <Box role="status">
                          {templates.status === 'loading' && (
                            <Typography variant="body2" color="text.secondary">
                              {t('dashboard.views.templates.loading')}
                            </Typography>
                          )}
                        </Box>
                        {templates.status === 'failed' && (
                          <OptionsLoadError
                            messageKey="dashboard.views.templates.loadFailed"
                            retryButtonId={failureId}
                            onRetry={() => {
                              beginRetry();
                              templates.onRetry();
                            }}
                            data-testid="dashboard-templates-load-error"
                          />
                        )}
                        {DASHBOARD_TEMPLATES.map(({ key }) => (
                          <Fragment key={key}>
                            <StartOption start={key} disabled={!templatesReady} />
                            <Box role="status">
                              {templatesReady && field.value === key && <LeftOutHint widgets={templates.leftOut(key)} />}
                            </Box>
                          </Fragment>
                        ))}
                      </Box>
                    )}
                  </RadioGroup>
                </FormControl>
              )}
            />
          )}
          <FormActions
            onCancel={onClose}
            loading={saving}
            disabled={Boolean(templates) && !templatesReady && isTemplate(watch('start'))}
            saveLabel={withStart ? t('common.create') : t('common.save')}
          />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}

function StartOption({ start, disabled }: { start: DashboardStart; disabled?: boolean }) {
  const { t } = useTranslation();
  return (
    <FormControlLabel
      value={start}
      disabled={disabled}
      control={<Radio slotProps={{ input: { id: radioId(start), 'aria-describedby': `dashboard-start-${start}` } }} />}
      sx={{ minHeight: 48, alignItems: 'flex-start', py: 0.5 }}
      data-testid={`dashboard-start-${start}`}
      disableTypography
      label={
        <span>
          <Typography component="span" sx={{ display: 'block', pt: 1 }}>
            {t(`dashboard.views.starts.${start}.label`)}
          </Typography>
          <Typography component="span" variant="body2" color="text.secondary" id={`dashboard-start-${start}`}>
            {t(`dashboard.views.starts.${start}.description`)}
          </Typography>
        </span>
      }
    />
  );
}

/** Which widgets of the chosen template the dashboard will do without, and why. */
function LeftOutHint({ widgets }: { widgets: LeftOutWidget[] }) {
  const { t } = useTranslation();
  if (widgets.length === 0) return null;
  return (
    <Alert severity="info" variant="outlined" role={undefined} data-testid="dashboard-template-left-out">
      {t('dashboard.views.templates.leftOut')}
      <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
        {widgets.map(({ widgetKey, reasonKey }) => (
          <li key={widgetKey}>{`${t(widgetLabelKey(widgetKey))}: ${t(reasonKey)}`}</li>
        ))}
      </Box>
    </Alert>
  );
}
