/**
 * The frost dates of a site (REQ-002, REQ-015-A §4): last frost, first frost and Ice Saints, each as day and month —
 * the year of the stored date means nothing. Next to every date stands where it comes from. An emptied date returns
 * to the value of the climate zone or, without one, to the assumed default.
 */
import { useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Typography from '@mui/material/Typography';
import { useWatch, type Control, type UseFormSetValue } from 'react-hook-form';
import FormMonthField from '@/components/form/FormMonthField';
import FormNumberField from '@/components/form/FormNumberField';
import type { Site } from '@/api/types';
import { DEFAULT_FROST_DAY, PROTECTED_LAST_FROST_DAY } from '@/utils/frostRule';
import { formatDateWith } from '@/utils/formatting';
import { FROST_DATE_KEYS, frostDatesToFields, type FrostDateKey, type SiteFormData } from './siteForm';

const PREFIX = 'pages.sites.frostDates';

interface SiteFrostDatesFieldsProps {
  control: Control<SiteFormData>;
  setValue: UseFormSetValue<SiteFormData>;
  /** The saved site; absent while creating one. */
  site?: Site | null;
}

export default function SiteFrostDatesFields({ control, setValue, site }: SiteFrostDatesFieldsProps) {
  const { t } = useTranslation();
  const type = useWatch({ control, name: 'type' });
  return (
    <Box data-testid="site-frost-dates">
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {t(`${PREFIX}.intro`)}
        {type === 'greenhouse' && ` ${t(`${PREFIX}.greenhouseHint`)}`}
      </Typography>
      {FROST_DATE_KEYS.map((key) => (
        <FrostDateField key={key} dateKey={key} control={control} setValue={setValue} site={site} />
      ))}
    </Box>
  );
}

function FrostDateField({
  dateKey,
  control,
  setValue,
  site,
}: SiteFrostDatesFieldsProps & { dateKey: FrostDateKey }) {
  const { t } = useTranslation();
  const headingId = useId();
  const sourceId = useId();
  const groupRef = useRef<HTMLDivElement>(null);
  const type = useWatch({ control, name: 'type' });
  const value = useWatch({ control, name: `frost_dates.${dateKey}` });
  const saved = frostDatesToFields(site).frost_dates[dateKey];

  const empty = value.day == null && value.month == null;
  const unchanged = value.day === saved.day && value.month === saved.month;
  let source: string;
  if (!empty) {
    source = unchanged ? t(`${PREFIX}.source.${savedSource(dateKey, site)}`) : t(`${PREFIX}.source.unsaved`);
  } else if (dateKey === 'first_frost_date_avg') {
    source = t(unchanged ? `${PREFIX}.source.none` : `${PREFIX}.source.clearedFirst`);
  } else {
    const assumed =
      dateKey === 'last_frost_date_avg' && type === 'greenhouse' ? PROTECTED_LAST_FROST_DAY : DEFAULT_FROST_DAY;
    const date = formatDateWith(new Date(2000, assumed.month - 1, assumed.day), {
      day: 'numeric',
      month: 'long',
    });
    // Only the last frost has a reference value of the climate zone to return to.
    const cleared = dateKey === 'last_frost_date_avg' ? 'clearedLast' : 'clearedEisheilige';
    source = t(`${PREFIX}.source.${unchanged ? 'assumed' : cleared}`, { date });
  }

  const clear = () => {
    setValue(`frost_dates.${dateKey}`, { day: null, month: null }, { shouldDirty: true, shouldValidate: true });
    // The button disappears with the date; without this the keyboard focus would fall back to the page.
    groupRef.current?.querySelector('input')?.focus();
  };

  return (
    <Box ref={groupRef} role="group" aria-labelledby={headingId} aria-describedby={sourceId} sx={{ mb: 2, maxWidth: 480 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1, minHeight: 44 }}>
        <Typography id={headingId} variant="subtitle2" component="h3">
          {t(`${PREFIX}.${dateKey}`)}
        </Typography>
        {!empty && (
          <Button
            variant="text"
            onClick={clear}
            aria-label={t(`${PREFIX}.clearLabel`, { name: t(`${PREFIX}.${dateKey}`) })}
            sx={{ minHeight: 44 }}
            data-testid={`frost-date-clear-${dateKey}`}
          >
            {t(`${PREFIX}.clear`)}
          </Button>
        )}
      </Box>
      {/* Day and month stay side by side on a phone: they are one value. */}
      <Box sx={{ display: 'grid', gridTemplateColumns: 'minmax(88px, 1fr) 2fr', columnGap: 2, alignItems: 'start' }}>
        <FormNumberField
          name={`frost_dates.${dateKey}.day`}
          control={control}
          label={t(`${PREFIX}.day`)}
          min={1}
          max={31}
          inputMode="numeric"
        />
        <FormMonthField name={`frost_dates.${dateKey}.month`} control={control} label={t(`${PREFIX}.month`)} includeEmpty />
      </Box>
      <Typography
        id={sourceId}
        variant="caption"
        component="p"
        color="text.secondary"
        data-testid={`frost-date-source-${dateKey}`}
      >
        {source}
      </Typography>
    </Box>
  );
}

/** Origin of a saved date. The Ice Saints are only ever entered; a `null` origin beside a date is an older entry. */
function savedSource(key: FrostDateKey, site: Site | null | undefined): 'manual' | 'zone' | 'unknown' {
  if (key === 'eisheilige_date') return 'manual';
  const source = key === 'last_frost_date_avg' ? site?.last_frost_date_source : site?.first_frost_date_source;
  return source ?? 'unknown';
}
