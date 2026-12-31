import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Stack from '@mui/material/Stack';
import type { GardenPhaseTargets, PhaseTargetNote, PhaseTargetSource } from '@/api/types';
import { formatNumberWithUnit } from '@/utils/formatting';
import { targetField } from './targetFields';

/** Whose VPD target applies decides the sentence: the own one stands, against the catalogue's the lower value wins. */
const VPD_SENTENCES: Record<PhaseTargetSource, string> = {
  garden: 'pages.gardenTargets.noteVpdOwn',
  climate: 'pages.gardenTargets.noteVpdClimate',
  catalogue: 'pages.gardenTargets.noteVpdCatalogue',
  none: 'pages.gardenTargets.noteVpdCatalogue',
};

/** What the server noted about the garden's own targets, in words; nothing is computed here. */
export default function TargetNotes({ climate }: { climate: GardenPhaseTargets }) {
  const { t } = useTranslation();
  if (climate.notes.length === 0) return null;

  const text = (note: PhaseTargetNote): string => {
    const { labelKey, unit } = targetField(note.field);
    const value = formatNumberWithUnit(note.value, unit);
    const reference = formatNumberWithUnit(note.reference_value, unit);
    if (note.code === 'far_from_catalogue') {
      return t('pages.gardenTargets.noteFar', { field: t(labelKey), value, reference });
    }
    if (note.code === 'night_not_cooler') return t('pages.gardenTargets.noteNight', { night: value, day: reference });
    const said = t(VPD_SENTENCES[climate.targets.vpd_target_kpa.source], { target: value, climate: reference });
    if (note.matching_humidity_percent === null) return said;
    const humidity = formatNumberWithUnit(note.matching_humidity_percent, '%');
    return `${said} ${t('pages.gardenTargets.noteVpdHumidity', { target: value, humidity })}`;
  };

  return (
    <Stack spacing={1} sx={{ mt: 2 }} data-testid="garden-target-notes">
      {climate.notes.map((note) => (
        <Alert
          key={`${note.code}-${note.field}`}
          severity={note.code === 'far_from_catalogue' ? 'info' : 'warning'}
          data-testid={`garden-target-note-${note.code}`}
        >
          {text(note)}
        </Alert>
      ))}
    </Stack>
  );
}
