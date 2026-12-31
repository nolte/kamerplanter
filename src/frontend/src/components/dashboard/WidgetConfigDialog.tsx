import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import Dialog from '@mui/material/Dialog';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import DialogActions from '@mui/material/DialogActions';
import TextField from '@mui/material/TextField';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import WidgetConfigField from '@/components/dashboard/WidgetConfigField';
import { widgetDefinition, widgetLabelKey } from '@/config/dashboardWidgetCatalog';
import { configValueError } from '@/lib/widgetConfig';

export default function WidgetConfigDialog({
  open,
  widgetKey,
  label,
  config,
  onClose,
  onSave,
}: {
  open: boolean;
  widgetKey: string;
  /** What the widget is called when that is more than its kind: numbered when the view holds several of the same. */
  label?: string;
  config: Record<string, unknown>;
  onClose: () => void;
  onSave: (config: Record<string, unknown>) => void;
}) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  // The same rules the server applies (REQ-045 §3.3a). Every setting is optional: an empty field removes it.
  const fields = Object.entries(widgetDefinition(widgetKey)?.configSchema ?? {});
  const [draft, setDraft] = useState<Record<string, unknown>>({ ...config });
  // Number fields holding text that is no number ("1e"). The browser reports their value as empty, which would read
  // as "remove this setting" (`badInput` is the only sign of it).
  const [unreadable, setUnreadable] = useState<Record<string, boolean>>({});

  const change = (name: string, value: unknown) =>
    setDraft((prev) => {
      const next = { ...prev };
      if (value === undefined) delete next[name];
      else next[name] = value;
      return next;
    });
  const errorOf = ([name, rule]: (typeof fields)[number]) => {
    const value = unreadable[name] ? NaN : draft[name];
    return value === undefined ? null : configValueError(rule, value);
  };
  const invalid = fields.some((field) => errorOf(field) !== null);

  const handleSave = () => {
    onSave(draft);
    onClose();
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      fullScreen={fullScreen}
      fullWidth
      maxWidth="xs"
      aria-labelledby="widget-config-dialog-title"
      data-testid="widget-config-dialog"
    >
      <DialogTitle id="widget-config-dialog-title">
        {t('dashboard.config.title', { widget: label ?? t(widgetLabelKey(widgetKey)) })}
      </DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {fields.length === 0 && (
            <TextField
              disabled
              label={t('dashboard.config.noOptions')}
              value=""
              variant="standard"
            />
          )}
          {fields.map((field, idx) => {
            const [name, rule] = field;
            return (
              <WidgetConfigField
                key={name}
                name={name}
                rule={rule}
                value={draft[name]}
                error={errorOf(field)}
                autoFocus={idx === 0}
                onChange={(value) => change(name, value)}
                onUnreadable={(isUnreadable) => setUnreadable((prev) => ({ ...prev, [name]: isUnreadable }))}
              />
            );
          })}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} sx={{ minHeight: 48 }}>
          {t('common.cancel')}
        </Button>
        <Button
          onClick={handleSave}
          variant="contained"
          disabled={invalid}
          sx={{ minHeight: 48 }}
          data-testid="widget-config-save"
        >
          {t('common.save')}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
