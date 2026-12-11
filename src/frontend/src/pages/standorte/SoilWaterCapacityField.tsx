/**
 * The site default of the soil-water store capacity (REQ-037 v1.6 §3.1, F-29): the usable field capacity in mm per
 * dm of root zone for every bed of the site whose substrate and soil texture give no value. Without it those beds
 * fall back to the single-day balance.
 *
 * Lead only (REQ-037 v1.6 Autorisierung): anyone else sees the value read-only, and the form leaves the key out of
 * its request (`soilWaterDefaultToPayload`). The help text names no example value and no recommended one (REQ-053
 * E-10) — there is no preset.
 */
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import type { Control } from 'react-hook-form';
import FormNumberField from '@/components/form/FormNumberField';
import { MAX_SOIL_WATER_CAPACITY_MM_PER_DM, MIN_SOIL_WATER_CAPACITY_MM_PER_DM, type SiteFormData } from './siteForm';

const PREFIX = 'pages.sites.soilWater';

interface SoilWaterCapacityFieldProps {
  control: Control<SiteFormData>;
  /** Whether the acting member may set and clear the value (the lead). */
  canChange: boolean;
}

export default function SoilWaterCapacityField({ control, canChange }: SoilWaterCapacityFieldProps) {
  const { t } = useTranslation();
  return (
    <Box data-testid="site-soil-water-capacity">
      <FormNumberField
        name="soil_water_capacity_default_mm_per_dm"
        control={control}
        label={t(`${PREFIX}.capacityDefault`)}
        helperText={t(`${PREFIX}.capacityDefaultHelper`)}
        placeholder={t(`${PREFIX}.capacityDefaultEmpty`)}
        suffix={t(`${PREFIX}.unit`)}
        min={MIN_SOIL_WATER_CAPACITY_MM_PER_DM}
        max={MAX_SOIL_WATER_CAPACITY_MM_PER_DM}
        step="any"
        inputMode="decimal"
        // `undefined` for the lead keeps a form-wide `disabled` in force (#1402 C).
        disabled={canChange ? undefined : true}
      />
      {!canChange && (
        <Typography
          variant="caption"
          color="text.secondary"
          component="p"
          sx={{ mt: -1, mb: 1.5 }}
          data-testid="site-soil-water-lead-only-hint"
        >
          {t(`${PREFIX}.leadOnlyHint`)}
        </Typography>
      )}
    </Box>
  );
}
