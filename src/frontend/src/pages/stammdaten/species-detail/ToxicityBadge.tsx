import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Box from '@mui/material/Box';
import Chip from '@mui/material/Chip';
import Typography from '@mui/material/Typography';
import type { Toxicity } from '@/api/types';

interface Props {
  toxicity: Toxicity | null | undefined;
}

/** The groups REQ-001 records, ordered by protective priority (children first). */
const GROUPS = [
  ['children', 'is_toxic_children'],
  ['cats', 'is_toxic_cats'],
  ['dogs', 'is_toxic_dogs'],
] as const;

/**
 * Level-independent species toxicity warning (REQ-001 / REQ-021 safety exception).
 *
 * Intentionally rendered outside any `useExpertiseLevel`/`ModuleGuard` gate: the
 * detail page mounts it unconditionally on every tab, for every experience level
 * including `beginner`, because it protects humans and pets. Do NOT wrap this in
 * an expertise-level or module-visibility guard.
 *
 * Three outcomes (#3456): a warning when the species is toxic, which also names the
 * groups nobody has data on; a calmer notice when nothing toxic is known but at least
 * one group is unknown; and `null` only when every group is confirmed not toxic.
 */
export default function ToxicityBadge({ toxicity }: Props) {
  const { t } = useTranslation();

  // Memoised because the new arrays feed mapped renders below. Missing data, a
  // missing field and `null` all mean "unknown"; only `false` is an all-clear.
  const { affectedGroups, unknownGroups } = useMemo(
    () => ({
      affectedGroups: GROUPS.filter(([, field]) => toxicity?.[field] === true).map(([g]) => g),
      unknownGroups: GROUPS.filter(([, field]) => toxicity?.[field] == null).map(([g]) => g),
    }),
    [toxicity],
  );

  const severity = toxicity?.severity ?? null;
  const hasSeverity = severity !== null && severity !== 'none';
  const isToxic = affectedGroups.length > 0 || hasSeverity;

  const unknownLine = unknownGroups.length > 0 && (
    <Typography variant="body2" data-testid="toxicity-unknown-groups">
      <strong>{t('pages.species.toxicity.unknownGroupsLabel')}:</strong>{' '}
      {unknownGroups.map((group) => t(`pages.species.toxicity.affected.${group}`)).join(', ')}
    </Typography>
  );

  if (!toxicity || !isToxic) {
    // Confirmed not toxic for every group → no notice, no false alarm.
    if (unknownGroups.length === 0) return null;
    return (
      <Alert
        severity="info"
        variant="outlined"
        role="note"
        sx={{ mb: 2 }}
        data-testid="species-toxicity-unknown"
      >
        <Typography variant="body2">{t('pages.species.toxicity.unknown')}</Typography>
        {unknownGroups.length < GROUPS.length && unknownLine}
      </Alert>
    );
  }

  // Severe toxicity gets the highest-contrast error palette; anything else uses
  // the amber warning palette. Both meet WCAG contrast on light/dark themes.
  // No `icon` override: MUI picks a severity-specific default (a filled error
  // glyph for `error`, a warning triangle for `warning`) so `severe` is also
  // visually distinct from `mild`/`moderate`, not just differently coloured.
  const muiSeverity = severity === 'severe' ? 'error' : 'warning';

  return (
    <Alert
      severity={muiSeverity}
      role="alert"
      aria-label={t('pages.species.toxicity.ariaLabel')}
      sx={{ mb: 2 }}
      data-testid="species-toxicity-badge"
    >
      <AlertTitle>{t('pages.species.toxicity.title')}</AlertTitle>
      <Typography variant="body2" sx={{ mb: affectedGroups.length > 0 ? 1 : 0 }}>
        {t('pages.species.toxicity.description')}
      </Typography>

      {affectedGroups.length > 0 && (
        <Box
          sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mb: 1 }}
          data-testid="toxicity-affected-groups"
        >
          {affectedGroups.map((group) => (
            <Chip
              key={group}
              size="small"
              color={muiSeverity}
              label={t(`pages.species.toxicity.affected.${group}`)}
              data-testid={`toxicity-affected-${group}`}
            />
          ))}
        </Box>
      )}

      {hasSeverity && (
        <Typography variant="body2">
          <strong>{t('pages.species.toxicity.severityLabel')}:</strong>{' '}
          {t(`enums.toxicitySeverity.${severity}`)}
        </Typography>
      )}

      {toxicity.toxic_parts.length > 0 && (
        <Typography variant="body2">
          <strong>{t('pages.species.toxicity.partsLabel')}:</strong>{' '}
          {toxicity.toxic_parts.join(', ')}
        </Typography>
      )}

      {toxicity.toxic_compounds.length > 0 && (
        <Typography variant="body2">
          <strong>{t('pages.species.toxicity.compoundsLabel')}:</strong>{' '}
          {toxicity.toxic_compounds.join(', ')}
        </Typography>
      )}

      {unknownLine}
    </Alert>
  );
}
