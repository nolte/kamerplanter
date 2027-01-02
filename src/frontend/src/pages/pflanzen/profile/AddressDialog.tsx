import { useId, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import FormControl from '@mui/material/FormControl';
import FormControlLabel from '@mui/material/FormControlLabel';
import FormLabel from '@mui/material/FormLabel';
import Radio from '@mui/material/Radio';
import RadioGroup from '@mui/material/RadioGroup';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import { isApiError } from '@/api/errors';
import { setPlantIdentityAddress } from '@/api/endpoints/plantIdentity';
import type { PlantIdentity } from '@/api/types';
import { formatDateTime } from '@/utils/formatting';
import { isProfileOutdated, profileErrorKey } from './profileErrors';
import { isOutcomeUnknown } from './profileNotice';
import ServerButton from './ServerButton';
import { useDiscardQuestion } from './useDiscardQuestion';

const ADDRESS = 'pages.plantIdentity.address';

/** i18n key of what is wrong with an address, in the order somebody would fix it. */
export function addressProblem(address: string): string | null {
  if (address.length < 3) return `${ADDRESS}.tooShort`;
  if (address.length > 40) return `${ADDRESS}.tooLong`;
  return /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(address) ? null : `${ADDRESS}.invalid`;
}

interface Refusal {
  text: string;
  suggestions: string[];
}

interface AddressDialogProps {
  identity: PlantIdentity;
  onClose: () => void;
  onSaved: (identity: PlantIdentity) => void;
  /** What is stored is not, or may not be, what this dialog was opened with. */
  onFailed: (error: unknown) => void;
}

/** Another address for the profile, and what becomes of the old one (PS-PI-011, PS-PI-016). Mounted while open. */
export default function AddressDialog({
  identity,
  onClose,
  onSaved,
  onFailed,
}: AddressDialogProps) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const titleId = useId();
  const oldId = useId();
  const [address, setAddress] = useState(identity.public_slug);
  const [oldAddress, setOldAddress] = useState<'redirect' | 'invalidate'>('redirect');
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState<Refusal | null>(null);
  const { leaving, question } = useDiscardQuestion(
    address !== identity.public_slug || oldAddress !== 'redirect',
  );
  const cancel = () => leaving(onClose);

  const refusalOf = (error: unknown): Refusal => {
    const say = (key: string, suggestions: string[] = []) => ({ text: t(key), suggestions });
    if (!isApiError(error)) return say(profileErrorKey(error));
    const until = formatDateTime(Date.now() + (error.retryAfterSeconds ?? 0) * 1000);
    switch (error.errorCode) {
      case 'identity.slug_taken':
        return say(`${ADDRESS}.taken`, error.details[0]?.suggestions);
      case 'identity.slug_reserved':
        return say(`${ADDRESS}.reserved`);
      case 'identity.slug_invalid':
        return say(`${ADDRESS}.invalid`);
      case 'identity.slug_change_limit':
        return { text: t(`${ADDRESS}.tooOften`, { date: until }), suggestions: [] };
      case 'identity.slug_check_limit':
        return { text: t(`${ADDRESS}.tooManyTries`, { date: until }), suggestions: [] };
      default:
        return say(profileErrorKey(error));
    }
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    const wanted = address.trim();
    if (wanted === identity.public_slug) {
      onClose();
      return;
    }
    const problemKey = addressProblem(wanted);
    if (problemKey !== null) {
      setFailure({ text: t(problemKey), suggestions: [] });
      return;
    }
    setSaving(true);
    setFailure(null);
    try {
      onSaved(await setPlantIdentityAddress(identity.plant_instance_key, wanted, oldAddress));
    } catch (error) {
      if (isProfileOutdated(error) || isOutcomeUnknown(error)) {
        onFailed(error);
        return;
      }
      setFailure(refusalOf(error));
      setSaving(false);
    }
  };

  return (
    <Dialog
      open
      onClose={saving ? undefined : cancel}
      fullScreen={fullScreen}
      maxWidth="sm"
      fullWidth
      aria-labelledby={titleId}
      slotProps={{ paper: { component: 'form', noValidate: true, onSubmit: save } as object }}
      data-testid="identity-address-dialog"
    >
      <DialogTitle id={titleId}>{t(`${ADDRESS}.title`)}</DialogTitle>
      <DialogContent>
        <TextField
          value={address}
          onChange={(event) => {
            setAddress(event.target.value);
            setFailure(null);
          }}
          label={t(`${ADDRESS}.label`)}
          helperText={t(`${ADDRESS}.hint`)}
          error={failure !== null}
          fullWidth
          autoFocus
          disabled={saving}
          sx={{ mt: 1 }}
          slotProps={{
            htmlInput: {
              autoCapitalize: 'none',
              autoComplete: 'off',
              spellCheck: false,
              'data-testid': 'identity-slug-input',
            },
          }}
        />
        {failure && (
          <Alert severity="error" sx={{ mt: 1 }} data-testid="identity-address-error">
            {failure.text}
          </Alert>
        )}
        {failure && failure.suggestions.length > 0 && (
          <Box
            sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1, mt: 1 }}
            data-testid="identity-address-suggestions"
          >
            <Typography variant="body2">{t(`${ADDRESS}.suggestions`)}</Typography>
            {failure.suggestions.map((free) => (
              <Chip
                key={free}
                label={free}
                onClick={() => {
                  setAddress(free);
                  setFailure(null);
                }}
                sx={{ height: 44, borderRadius: 6 }}
              />
            ))}
          </Box>
        )}
        <FormControl sx={{ mt: 3 }} disabled={saving}>
          <FormLabel id={oldId}>{t(`${ADDRESS}.oldTitle`)}</FormLabel>
          <RadioGroup
            aria-labelledby={oldId}
            value={oldAddress}
            onChange={(_, mode) => setOldAddress(mode as typeof oldAddress)}
          >
            {(['redirect', 'invalidate'] as const).map((mode) => (
              <FormControlLabel
                key={mode}
                value={mode}
                control={<Radio />}
                label={t(`${ADDRESS}.${mode}`)}
                sx={{ minHeight: 44 }}
                data-testid={`identity-slug-mode-${mode}`}
              />
            ))}
          </RadioGroup>
        </FormControl>
      </DialogContent>
      <DialogActions>
        <Button onClick={cancel} disabled={saving} sx={{ minHeight: 44 }}>
          {t('common.cancel')}
        </Button>
        <ServerButton
          type="submit"
          variant="contained"
          loading={saving}
          sx={{ minHeight: 44 }}
          data-testid="identity-address-save"
        >
          {t('common.save')}
        </ServerButton>
      </DialogActions>
      {question}
    </Dialog>
  );
}
