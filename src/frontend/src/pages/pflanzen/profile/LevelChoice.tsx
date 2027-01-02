import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import FormControl from '@mui/material/FormControl';
import FormControlLabel from '@mui/material/FormControlLabel';
import FormHelperText from '@mui/material/FormHelperText';
import Radio from '@mui/material/Radio';
import RadioGroup from '@mui/material/RadioGroup';
import Switch from '@mui/material/Switch';
import Typography from '@mui/material/Typography';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import type { IdentityVisibility, VisibilityRestriction } from '@/api/types';
import WhoSeesWhat from './WhoSeesWhat';

interface LevelChoiceProps {
  value: IdentityVisibility;
  onChange: (level: IdentityVisibility) => void;
  indexing: boolean;
  onIndexingChange: (allowed: boolean) => void;
  restriction: VisibilityRestriction | null;
  /** The operator blocked this very profile: the server refuses every wider level. */
  isSuspended?: boolean;
  /** Nobody outside the garden has ever been able to see it: the photos are looked through once (PS-PRI-013). */
  firstTime: boolean;
  name: string;
  showsOwnActions: boolean | null;
  /** The element that says what is asked. */
  labelledBy: string;
}

/** What keeps the profile in the garden whatever is chosen; `not_confirmed` is no such reason. */
export function restrictionTextKey(restriction: VisibilityRestriction | null): string | null {
  if (restriction === 'regulated_species') return 'pages.plantIdentity.level.regulated';
  if (restriction === 'public_profiles_disabled') return 'pages.plantIdentity.level.disabled';
  if (restriction === 'operator_blocked') return 'pages.plantIdentity.level.blocked';
  return null;
}

/** „Wer darf das sehen?“ — two levels in front, the third one behind "more options" (PS-UX-002, PS-UX-003). */
export default function LevelChoice({
  value,
  onChange,
  indexing,
  onIndexingChange,
  restriction,
  isSuspended = false,
  firstTime,
  name,
  showsOwnActions,
  labelledBy,
}: LevelChoiceProps) {
  const { t } = useTranslation();
  const groupName = useId();
  const publicId = useId();
  const [moreOpen, setMoreOpen] = useState(false);
  const showsPublic = moreOpen || value === 'public';
  const blockedKey = isSuspended
    ? 'pages.plantIdentity.notice.suspended'
    : restrictionTextKey(restriction);

  const option = (level: IdentityVisibility, notes: string[]) => {
    const helpId = `${groupName}-${level}`;
    return (
      <Box sx={{ py: 1 }}>
        <FormControlLabel
          value={level}
          disabled={level !== 'internal' && blockedKey !== null}
          control={<Radio slotProps={{ input: { 'aria-describedby': helpId } }} />}
          label={t(`enums.identityVisibility.${level}`)}
          sx={{ minHeight: 44 }}
          data-testid={`identity-visibility-${level}`}
        />
        <Box id={helpId} sx={{ pl: 4 }}>
          {notes.map((note) => (
            <Typography key={note} variant="body2" color="text.secondary">
              {t(`pages.plantIdentity.level.${note}`)}
            </Typography>
          ))}
        </Box>
      </Box>
    );
  };

  return (
    <FormControl fullWidth>
      <RadioGroup
        aria-labelledby={labelledBy}
        name={groupName}
        value={value}
        onChange={(_, level) => onChange(level as IdentityVisibility)}
      >
        {option('internal', ['internal'])}
        {option('unlisted', ['unlisted', 'unlistedNote'])}
        {value !== 'public' && (
          <Button
            onClick={() => setMoreOpen((open) => !open)}
            aria-expanded={showsPublic}
            aria-controls={publicId}
            endIcon={
              <ExpandMoreIcon sx={{ transform: showsPublic ? 'rotate(180deg)' : undefined }} />
            }
            sx={{ alignSelf: 'flex-start', minHeight: 44 }}
            data-testid="identity-more-options"
          >
            {t('pages.plantIdentity.level.more')}
          </Button>
        )}
        <Box id={publicId}>{showsPublic && option('public', ['public', 'publicNote'])}</Box>
      </RadioGroup>

      {blockedKey && (
        <Alert severity="info" sx={{ mt: 1 }} data-testid="identity-level-restricted">
          {t(blockedKey)}
        </Alert>
      )}
      {value !== 'internal' && blockedKey === null && (
        <Box sx={{ mt: 1, display: 'grid', gap: 2 }}>
          <WhoSeesWhat name={name} showsOwnActions={showsOwnActions} />
          {firstTime && (
            <Alert severity="warning" data-testid="identity-photo-hint">
              {t('pages.plantIdentity.level.photoHint')}
            </Alert>
          )}
          {value === 'public' && (
            <Box>
              <FormControlLabel
                control={
                  <Switch
                    checked={indexing}
                    onChange={(_, allowed) => onIndexingChange(allowed)}
                    slotProps={{ input: { 'aria-describedby': `${groupName}-indexing` } }}
                  />
                }
                label={t('pages.plantIdentity.level.indexing')}
                sx={{ minHeight: 44 }}
                data-testid="identity-indexing"
              />
              <FormHelperText id={`${groupName}-indexing`}>
                {t('pages.plantIdentity.level.indexingHelp')}
              </FormHelperText>
            </Box>
          )}
        </Box>
      )}
    </FormControl>
  );
}
