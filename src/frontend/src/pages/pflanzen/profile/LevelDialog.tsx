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
import { isProfileOutdated, profileErrorKey } from './profileErrors';
import { isOutcomeUnknown } from './profileNotice';
import ServerButton from './ServerButton';
import { useDiscardQuestion } from './useDiscardQuestion';
import { useTextHints } from './useTextHints';

interface LevelDialogProps {
  identity: PlantIdentity;
  /** `null`: could not be read. */
  showsOwnActions: boolean | null;
  onClose: () => void;
  onSaved: (identity: PlantIdentity) => void;
  /** Nothing was saved, and the person wants to change the texts that were asked about. */
  onChangeTexts: () => void;
  /** What is stored is not, or may not be, what this dialog was opened with. */
  onFailed: (error: unknown) => void;
}

/** „Wer darf das sehen?“ for a profile that exists. Mounted while open. */
export default function LevelDialog({
  identity,
  showsOwnActions,
  onClose,
  onSaved,
  onChangeTexts,
  onFailed,
}: LevelDialogProps) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const titleId = useId();
  const { askingAboutTexts, dialog } = useTextHints();
  const [level, setLevel] = useState(identity.visibility);
  const [indexing, setIndexing] = useState(identity.allow_indexing);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { leaving, question } = useDiscardQuestion(
    level !== identity.visibility || indexing !== identity.allow_indexing,
  );
  const cancel = () => leaving(onClose);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const saved = await askingAboutTexts((confirmed) =>
        setPlantIdentityVisibility(identity.plant_instance_key, level, indexing, confirmed),
      );
      if (saved !== null) onSaved(saved);
      else onChangeTexts();
    } catch (err) {
      if (isProfileOutdated(err) || isOutcomeUnknown(err)) {
        onFailed(err);
        return;
      }
      setError(profileErrorKey(err));
      setSaving(false);
    }
  };

  return (
    <>
      <Dialog
        open
        onClose={saving ? undefined : cancel}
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
            isSuspended={identity.status === 'suspended'}
            firstTime={identity.published_at === null}
            name={identity.display_name}
            showsOwnActions={showsOwnActions}
            labelledBy={titleId}
          />
          {error && (
            <Alert severity="error" sx={{ mt: 2 }} data-testid="identity-level-error">
              {t(error)}
            </Alert>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={cancel} disabled={saving} sx={{ minHeight: 44 }}>
            {t('common.cancel')}
          </Button>
          <ServerButton
            variant="contained"
            onClick={() => void save()}
            loading={saving}
            sx={{ minHeight: 44 }}
            data-testid="identity-level-save"
          >
            {t('pages.plantIdentity.level.save')}
          </ServerButton>
        </DialogActions>
      </Dialog>
      {dialog}
      {question}
    </>
  );
}
