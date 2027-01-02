import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import { setPlantIdentityVisibility } from '@/api/endpoints/plantIdentity';
import type { PlantIdentity } from '@/api/types';
import LevelChoice from './LevelChoice';
import { profileErrorKey } from './profileErrors';
import { useTextHints } from './useTextHints';

interface LevelDialogProps {
  identity: PlantIdentity;
  onClose: () => void;
  onSaved: (identity: PlantIdentity) => void;
}

/** „Wer darf das sehen?“ for a profile that exists. Mounted while open. */
export default function LevelDialog({ identity, onClose, onSaved }: LevelDialogProps) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const titleId = useId();
  const { askingAboutTexts, dialog } = useTextHints();
  const [level, setLevel] = useState(identity.visibility);
  const [indexing, setIndexing] = useState(identity.allow_indexing);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const saved = await askingAboutTexts((confirmed) =>
        setPlantIdentityVisibility(identity.plant_instance_key, level, indexing, confirmed),
      );
      if (saved !== null) onSaved(saved);
      else onClose();
    } catch (err) {
      setError(profileErrorKey(err));
      setSaving(false);
    }
  };

  return (
    <>
      <Dialog
        open
        onClose={saving ? undefined : onClose}
        fullScreen={fullScreen}
        maxWidth="sm"
        fullWidth
        aria-labelledby={titleId}
        data-testid="identity-level-dialog"
      >
        <DialogTitle id={titleId}>{t('pages.plantIdentity.level.title')}</DialogTitle>
        <DialogContent>
          <LevelChoice
            value={level}
            onChange={setLevel}
            indexing={indexing}
            onIndexingChange={setIndexing}
            restriction={identity.visibility_restriction}
            firstTime={identity.published_at === null}
            since={identity.since_date}
            labelledBy={titleId}
          />
          {error && (
            <Alert severity="error" sx={{ mt: 2 }} data-testid="identity-level-error">
              {t(error)}
            </Alert>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} disabled={saving} sx={{ minHeight: 44 }}>
            {t('common.cancel')}
          </Button>
          <Button
            variant="contained"
            onClick={() => void save()}
            loading={saving}
            sx={{ minHeight: 44 }}
            data-testid="identity-level-save"
          >
            {t('pages.plantIdentity.level.save')}
          </Button>
        </DialogActions>
      </Dialog>
      {dialog}
    </>
  );
}
