import { lazy, Suspense, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import Typography from '@mui/material/Typography';
import EditIcon from '@mui/icons-material/Edit';
import HelpTooltip from '@/components/common/HelpTooltip';
import type { GardenPhaseTargets, PhaseTarget, PhotoperiodSource } from '@/api/types';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { formatNumberWithUnit } from '@/utils/formatting';
import TargetNotes from './TargetNotes';
import { TARGET_FIELDS, type TargetField } from './targetFields';

const GardenTargetsDialog = lazy(() => import('./GardenTargetsDialog'));

interface Props {
  climate: GardenPhaseTargets;
  speciesName: string;
  phaseLabel: string;
  /** Where the catalogue's light hours came from; `null` = unknown, `undefined` = the catalogue has no profile. */
  photoperiodSource?: PhotoperiodSource | null;
  onChanged: (climate: GardenPhaseTargets) => void;
}

/** The climate and light targets of a phase as they apply in the garden, each with its origin (REQ-003 §3a, #3460). */
export default function GardenTargetsCard({ climate, speciesName, phaseLabel, photoperiodSource, onChanged }: Props) {
  const { t } = useTranslation();
  const { canEdit, hasTenant } = useTenantPermissions();
  const [open, setOpen] = useState(false);
  // The targets the dialog was opened with. A later read changes the card, never the form somebody is typing into.
  // The dialog's chunk loads with the first opening; afterwards it stays, so its closing transition can run.
  const [edited, setEdited] = useState<GardenPhaseTargets | null>(null);

  return (
    <Card variant="outlined" data-testid="garden-targets-card">
      <CardContent>
        <Box
          sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 1, mb: 1 }}
        >
          <Typography variant="subtitle2" color="text.secondary">
            {t('pages.gardenTargets.cardTitle')}
          </Typography>
          {climate.phase_exists && (!hasTenant || canEdit) && (
            <Button
              variant="outlined"
              startIcon={<EditIcon />}
              sx={{ minHeight: 48 }}
              onClick={() => {
                setEdited(climate);
                setOpen(true);
              }}
              data-testid="edit-garden-targets-button"
            >
              {t('pages.gardenTargets.edit')}
            </Button>
          )}
        </Box>
        {TARGET_FIELDS.map((field) => (
          <TargetRow
            key={field.name}
            field={field}
            target={climate.targets[field.name]}
            hasCatalogueProfile={climate.has_catalogue_profile}
            photoperiodSource={field.name === 'photoperiod_hours' ? photoperiodSource : undefined}
          />
        ))}
        <TargetNotes climate={climate} />
      </CardContent>
      {edited && (
        <Suspense fallback={null}>
          <GardenTargetsDialog
            open={open}
            onClose={() => setOpen(false)}
            onSaved={(changed) => {
              setOpen(false);
              onChanged(changed);
            }}
            climate={edited}
            speciesName={speciesName}
            phaseLabel={phaseLabel}
          />
        </Suspense>
      )}
    </Card>
  );
}

interface TargetRowProps {
  field: TargetField;
  target: PhaseTarget;
  hasCatalogueProfile: boolean;
  photoperiodSource?: PhotoperiodSource | null;
}

function TargetRow({ field, target, hasCatalogueProfile, photoperiodSource }: TargetRowProps) {
  const { t } = useTranslation();
  const isVpd = field.name === 'vpd_target_kpa';
  const own = target.source === 'garden';

  // Without a VPD target, "no target" is what the garden or the catalogue's profile states; every other missing value
  // is one nobody stated.
  const shown = (value: number | null, stated: boolean): string => {
    if (value !== null) return formatNumberWithUnit(value, field.unit);
    return t(isVpd && stated ? 'pages.gardenTargets.noVpdTarget' : 'pages.gardenTargets.noCatalogueValue');
  };
  const catalogueStates = target.catalogue_value !== null || (isVpd && hasCatalogueProfile);
  const catalogue = catalogueStates
    ? t('pages.gardenTargets.catalogueValue', { value: shown(target.catalogue_value, true) })
    : t('pages.gardenTargets.noCatalogueValue');
  const origin = {
    garden: catalogue,
    climate: `${t('pages.gardenTargets.fromClimate')} ${catalogue}`,
    catalogue: catalogueStates ? t('pages.gardenTargets.fromCatalogue') : null,
    none: null,
  }[target.source];

  return (
    <Box
      sx={{ display: 'flex', justifyContent: 'space-between', gap: 1, py: 0.75 }}
      data-testid={`garden-target-${field.name}`}
      data-source={target.source}
    >
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
        <Typography variant="body2" color="text.secondary">
          {t(field.labelKey)}
        </Typography>
        {field.helpTerm && <HelpTooltip term={field.helpTerm} iconOnly />}
      </Box>
      <Box sx={{ textAlign: 'right' }}>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', alignItems: 'center', gap: 0.75 }}>
          {own && <Chip size="small" color="primary" variant="outlined" label={t('pages.gardenTargets.ownValue')} />}
          <Typography variant="body2">{shown(target.value, target.source !== 'none')}</Typography>
        </Box>
        {origin && (
          <Typography variant="caption" color="text.secondary" component="p">
            {origin}
          </Typography>
        )}
        {!own && photoperiodSource !== undefined && (
          <Typography variant="caption" color="text.secondary" component="p" data-testid="profile-photoperiod-source">
            {photoperiodSource
              ? t(`enums.photoperiodSource.${photoperiodSource}`)
              : t('pages.profiles.photoperiodSourceUnknown')}
          </Typography>
        )}
      </Box>
    </Box>
  );
}
