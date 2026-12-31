import { useCallback, useMemo, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import Autocomplete from '@mui/material/Autocomplete';
import FormControlLabel from '@mui/material/FormControlLabel';
import MenuItem from '@mui/material/MenuItem';
import Switch from '@mui/material/Switch';
import TextField from '@mui/material/TextField';
import * as sitesApi from '@/api/endpoints/sites';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import type { WidgetConfigRule } from '@/config/dashboardWidgetCatalog';
import { useAsyncOptions } from '@/hooks/useAsyncOptions';
import type { ConfigError } from '@/lib/widgetConfig';
import { compareText } from '@/utils/formatting';

interface WidgetConfigFieldProps {
  name: string;
  rule: WidgetConfigRule;
  value: unknown;
  error: ConfigError | null;
  autoFocus: boolean;
  /** `undefined` removes the setting. */
  onChange: (value: unknown) => void;
  /** The field holds text that is no number; the browser reports its value as empty. */
  onUnreadable: (unreadable: boolean) => void;
}

/** A location by its key, offered with its path of names (bed › garden). A deleted one is told, not hidden. */
function LocationField({ name, value, autoFocus, onChange }: WidgetConfigFieldProps) {
  const { t } = useTranslation();
  const load = useCallback(() => sitesApi.listAllLocationOptions(), []);
  const { options, loading, settled, error, reload } = useAsyncOptions(load);

  const labels = useMemo(() => {
    const byKey = new Map(options.map((option) => [option.key, option]));
    return new Map(
      options.map((option) => {
        const path = [option.name];
        const seen = new Set([option.key]);
        let parent = option.parent_location_key;
        while (parent && !seen.has(parent)) {
          seen.add(parent);
          const location = byKey.get(parent);
          if (!location) break;
          path.unshift(location.name);
          parent = location.parent_location_key;
        }
        return [option.key, path.join(' › ')];
      }),
    );
  }, [options]);

  const selected = typeof value === 'string' ? value : null;
  // The field takes a value's name when the value arrives, not when the names do: it gets none before they are there.
  const known = settled && !loading && !error;
  const gone = known && selected !== null && !labels.has(selected);
  const labelOf = (key: string) => labels.get(key) ?? t('dashboard.config.location.goneOption');
  const keys = [...labels.keys()].sort((a, b) => compareText(labelOf(a), labelOf(b)));

  return (
    <>
      <Autocomplete
        options={gone ? [selected, ...keys] : keys}
        value={known ? selected : null}
        disabled={!known}
        onChange={(_, key) => onChange(key ?? undefined)}
        getOptionLabel={labelOf}
        loading={loading}
        renderInput={(params) => (
          <TextField
            {...params}
            label={t(`dashboard.config.fields.${name}`)}
            placeholder={loading ? t('common.loading') : error ? undefined : t('dashboard.config.location.all')}
            autoFocus={autoFocus}
            error={gone}
            helperText={t(`dashboard.config.location.${gone ? 'gone' : 'help'}`)}
          />
        )}
        slotProps={{ clearIndicator: { sx: { minWidth: 44, minHeight: 44 } } }}
        data-testid={`config-field-${name}`}
      />
      {error && <OptionsLoadError onRetry={reload} />}
    </>
  );
}

/** One setting of a widget, drawn as its rule describes it (REQ-045 §3.3a). */
export default function WidgetConfigField(props: WidgetConfigFieldProps) {
  const { name, rule, value, error, autoFocus, onChange, onUnreadable } = props;
  const { t } = useTranslation();
  const label = t(`dashboard.config.fields.${name}`, { defaultValue: name });

  if (rule.format === 'location') return <LocationField {...props} />;

  if (rule.type === 'boolean') {
    return (
      <FormControlLabel
        label={label}
        sx={{ minHeight: 48 }}
        control={
          <Switch
            checked={(value ?? rule.default ?? false) === true}
            onChange={(_, checked) => onChange(checked)}
            autoFocus={autoFocus}
            slotProps={{ input: { 'data-testid': `config-field-${name}` } as Record<string, unknown> }}
          />
        }
      />
    );
  }

  if (rule.choices) {
    const choices = rule.choices;
    return (
      <TextField
        select
        fullWidth
        label={label}
        autoFocus={autoFocus}
        // Values of an item are text; the choice it stands for keeps its type.
        value={String(value ?? rule.default ?? '')}
        onChange={(e) => onChange(choices.find((choice) => String(choice) === e.target.value))}
        error={error !== null}
        helperText={error ? t(error.messageKey) : undefined}
        slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}
        data-testid={`config-field-${name}`}
      >
        {rule.default === undefined && <MenuItem value="">{t('dashboard.config.all')}</MenuItem>}
        {choices.map((choice) => (
          <MenuItem key={choice} value={String(choice)}>
            {t(`dashboard.config.choices.${name}.${choice}`)}
          </MenuItem>
        ))}
      </TextField>
    );
  }

  const isNumber = rule.type === 'integer';
  const range = isNumber && t('dashboard.config.range', { min: rule.minimum, max: rule.maximum });
  return (
    <TextField
      label={label}
      type={isNumber ? 'number' : 'text'}
      autoFocus={autoFocus}
      value={(value as string | number | undefined) ?? ''}
      placeholder={rule.default === undefined ? undefined : String(rule.default)}
      onChange={(e) => {
        const text = e.target.value;
        onChange(text === '' ? undefined : isNumber ? Number(text) : text);
      }}
      error={error !== null}
      helperText={error ? t(error.messageKey, { ...error.values }) : range}
      fullWidth
      slotProps={{
        ...(rule.default === undefined ? {} : { inputLabel: { shrink: true } }),
        htmlInput: {
          // Not `onChange`: React leaves it out while the reported value stays empty.
          onInput: ({ currentTarget }: FormEvent<HTMLInputElement>) => onUnreadable(currentTarget.validity.badInput),
          'data-testid': `config-field-${name}`,
          ...(isNumber ? { inputMode: 'numeric', min: rule.minimum, max: rule.maximum } : {}),
        },
      }}
    />
  );
}
