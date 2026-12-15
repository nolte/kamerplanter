/**
 * "Does rain count here?" — the per-location override of the rain exposure (REQ-037 v1.6 §3.1, F-29).
 *
 * Three values, like the frost exposure: the default of the site type (`null` — outdoor counts, greenhouse, balcony
 * and every indoor type do not), yes (`true`) or no (`false`). Measured and forecast rain lower the irrigation
 * demand only where rain counts.
 *
 * Lead only (REQ-037 v1.6 Autorisierung): anyone else sees the value read-only, and the form leaves the key out of
 * its request (`rainExposureToPayload`), which keeps the stored value.
 */
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import type { Control, FieldValues, Path } from 'react-hook-form';
import FormSelectField from '@/components/form/FormSelectField';
import type { SiteType } from '@/api/types';

export const RAIN_EXPOSURE_VALUES = ['inherit', 'counts', 'not_counted'] as const;
type RainExposure = (typeof RAIN_EXPOSURE_VALUES)[number];

/** The site types under open sky, where rain counts by default — mirrors the backend `RAIN_EXPOSED_SITE_TYPES`. */
const RAIN_EXPOSED_SITE_TYPES: readonly SiteType[] = ['outdoor'];

/** Whether rain counts at a location of this site type when the location does not override it. */
function rainCountsByDefault(siteType: SiteType): boolean {
  return RAIN_EXPOSED_SITE_TYPES.includes(siteType);
}

/** The stored `rain_exposed` as the three-valued form value. */
export function rainExposureFromApi(value: boolean | null | undefined): RainExposure {
  if (value === true) return 'counts';
  if (value === false) return 'not_counted';
  return 'inherit';
}

/**
 * The override as the request carries it: the lead sends it (`null` = the site type's default), anyone else leaves
 * the key out — a body without the key keeps the stored value and can never be the change the server refuses.
 */
export function rainExposureToPayload(value: RainExposure, canChange: boolean): { rain_exposed?: boolean | null } {
  if (!canChange) return {};
  if (value === 'counts') return { rain_exposed: true };
  if (value === 'not_counted') return { rain_exposed: false };
  return { rain_exposed: null };
}

interface RainExposureFieldProps<T extends FieldValues> {
  name: Path<T>;
  control: Control<T>;
  /** Whether the acting member may change the override (the lead). */
  canChange: boolean;
  /** The type of the location's site, when known: the "default" option then says what the default is here. */
  siteType?: SiteType | null;
}

export default function RainExposureField<T extends FieldValues>({
  name,
  control,
  canChange,
  siteType,
}: RainExposureFieldProps<T>) {
  const { t } = useTranslation();
  const inheritLabel =
    siteType != null
      ? t('pages.locations.rainExposureInheritKnown', {
        siteType: t(`enums.siteType.${siteType}`),
        effect: t(
          rainCountsByDefault(siteType)
            ? 'pages.locations.rainExposureEffectCounts'
            : 'pages.locations.rainExposureEffectNotCounted',
        ),
      })
      : t('enums.rainExposure.inherit');
  const options = RAIN_EXPOSURE_VALUES.map((value) => ({
    value,
    label: value === 'inherit' ? inheritLabel : t(`enums.rainExposure.${value}`),
  }));
  return (
    <Box data-testid="location-rain-exposure">
      <FormSelectField
        name={name}
        control={control}
        label={t('pages.locations.rainExposure')}
        helperText={t('pages.locations.rainExposureHelper')}
        options={options}
        // `undefined` for the lead keeps a form-wide `disabled` in force (#1402 C).
        disabled={canChange ? undefined : true}
      />
      {!canChange && (
        <Typography
          variant="caption"
          color="text.secondary"
          component="p"
          sx={{ mt: -1, mb: 1.5 }}
          data-testid="location-rain-exposure-lead-only-hint"
        >
          {t('pages.locations.rainExposureLeadOnlyHint')}
        </Typography>
      )}
    </Box>
  );
}
