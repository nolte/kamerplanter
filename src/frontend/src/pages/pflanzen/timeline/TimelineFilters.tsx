import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import FilterListIcon from '@mui/icons-material/FilterList';
import type { PlantEventType } from '@/api/types';
import { COMMON_EVENT_TYPES, MORE_EVENT_TYPES, OFFERED_ORIGINS } from './timelineEvents';
import {
  hasFilters,
  isRangeInvalid,
  NO_TIMELINE_FILTERS,
  type TimelineFilterState,
} from './timelineFilterState';

interface TimelineFiltersProps {
  value: TimelineFilterState;
  onChange: (next: TimelineFilterState) => void;
}

function toggled<T>(list: readonly T[], entry: T): T[] {
  return list.includes(entry) ? list.filter((other) => other !== entry) : [...list, entry];
}

interface FilterChipProps {
  label: string;
  selected: boolean;
  onToggle: () => void;
  testId: string;
}

function FilterChip({ label, selected, onToggle, testId }: FilterChipProps) {
  return (
    <Chip
      label={label}
      onClick={onToggle}
      color={selected ? 'primary' : 'default'}
      variant={selected ? 'filled' : 'outlined'}
      aria-pressed={selected}
      sx={{ minHeight: 44, borderRadius: 6 }}
      data-testid={testId}
    />
  );
}

const CHIP_ROW = { display: 'flex', flexWrap: 'wrap', gap: 1 } as const;

/** Filter by kind, origin and period. The everyday kinds stand open, the rest one tap away. */
export default function TimelineFilters({ value, onChange }: TimelineFiltersProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const typesId = useId();
  const originsId = useId();
  const panelId = useId();
  const rangeInvalid = isRangeInvalid(value);

  const typeChip = (type: PlantEventType) => (
    <FilterChip
      key={type}
      label={t(`enums.plantEventType.${type}`)}
      selected={value.types.includes(type)}
      onToggle={() => onChange({ ...value, types: toggled(value.types, type) })}
      testId={`timeline-filter-${type}`}
    />
  );

  return (
    <Box sx={{ mb: 2 }} data-testid="timeline-filters">
      <Typography id={typesId} variant="body2" color="text.secondary" sx={{ mb: 0.5 }}>
        {t('pages.plantTimeline.filters.types')}
      </Typography>
      <Box role="group" aria-labelledby={typesId} sx={CHIP_ROW}>
        {COMMON_EVENT_TYPES.map(typeChip)}
        {open && MORE_EVENT_TYPES.map(typeChip)}
      </Box>
      <Box id={panelId} hidden={!open}>
        {open && (
          <>
            <Typography id={originsId} variant="body2" color="text.secondary" sx={{ mt: 1.5, mb: 0.5 }}>
              {t('pages.plantTimeline.filters.origins')}
            </Typography>
            <Box role="group" aria-labelledby={originsId} sx={CHIP_ROW}>
              {OFFERED_ORIGINS.map((origin) => (
                <FilterChip
                  key={origin}
                  label={t(`enums.eventOrigin.${origin}`)}
                  selected={value.origins.includes(origin)}
                  onToggle={() => onChange({ ...value, origins: toggled(value.origins, origin) })}
                  testId={`timeline-filter-origin-${origin}`}
                />
              ))}
            </Box>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5, mt: 2 }}>
              <TextField
                type="date"
                label={t('pages.plantTimeline.filters.from')}
                value={value.from}
                onChange={(e) => onChange({ ...value, from: e.target.value })}
                slotProps={{ inputLabel: { shrink: true } }}
                sx={{ minWidth: { xs: '100%', sm: 180 } }}
                data-testid="timeline-filter-from"
              />
              <TextField
                type="date"
                label={t('pages.plantTimeline.filters.to')}
                value={value.to}
                onChange={(e) => onChange({ ...value, to: e.target.value })}
                error={rangeInvalid}
                helperText={rangeInvalid ? t('pages.plantTimeline.filters.rangeInvalid') : undefined}
                slotProps={{ inputLabel: { shrink: true } }}
                sx={{ minWidth: { xs: '100%', sm: 180 } }}
                data-testid="timeline-filter-to"
              />
            </Box>
          </>
        )}
      </Box>
      <Box sx={{ ...CHIP_ROW, mt: 0.5 }}>
        <Button
          startIcon={<FilterListIcon />}
          onClick={() => setOpen((shown) => !shown)}
          aria-expanded={open}
          aria-controls={panelId}
          sx={{ minHeight: 44 }}
          data-testid="timeline-filter-toggle"
        >
          {t(open ? 'pages.plantTimeline.filters.fewer' : 'pages.plantTimeline.filters.more')}
        </Button>
        {hasFilters(value) && (
          <Button
            onClick={() => onChange(NO_TIMELINE_FILTERS)}
            sx={{ minHeight: 44 }}
            data-testid="timeline-filter-reset"
          >
            {t('pages.plantTimeline.filters.reset')}
          </Button>
        )}
      </Box>
    </Box>
  );
}
