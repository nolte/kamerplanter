import { useId, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogContentText from '@mui/material/DialogContentText';
import DialogTitle from '@mui/material/DialogTitle';
import Link from '@mui/material/Link';
import TextField from '@mui/material/TextField';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import StepUpConfirmDialog from '@/components/common/StepUpConfirmDialog';
import { deletePlantIdentity } from '@/api/endpoints/plantIdentity';
import type { PlantIdentity } from '@/api/types';
import { isLightMode } from '@/config/mode';
import { isProfileOutdated, profileErrorKey } from './profileErrors';
import ServerButton from './ServerButton';

/** Also the surface the identity provider leads back to. */
export const DELETE_SURFACE = 'identity-delete-step-up';

const TEST_IDS = {
  dialog: 'identity-delete-dialog',
  echo: 'identity-delete-confirm-input',
  confirm: 'identity-delete-confirm',
} as const;

interface DeleteProfileDialogProps {
  identity: PlantIdentity;
  open: boolean;
  onClose: () => void;
  onDeleted: () => void;
  /** Somebody else changed or deleted it. */
  onOutdated: () => void;
  /** The way back that fits most cases; `null` when the profile is hidden already. */
  onHideInstead: (() => void) | null;
}

/** PS-PI-015 — the rare, final action: for the lead, with the address typed and a fresh confirmation of who it is. */
export default function DeleteProfileDialog({
  identity,
  open,
  onClose,
  onDeleted,
  onOutdated,
  onHideInstead,
}: DeleteProfileDialogProps) {
  const { t } = useTranslation();
  const description = (
    <>
      {t('pages.plantIdentity.delete.message')}
      {onHideInstead && (
        <>
          {'\n\n'}
          {t('pages.plantIdentity.delete.alternative')}{' '}
          <Link
            component="button"
            type="button"
            onClick={onHideInstead}
            sx={{ verticalAlign: 'baseline', minHeight: 44 }}
            data-testid="identity-delete-hide-instead"
          >
            {t('pages.plantIdentity.card.hide')}
          </Link>
        </>
      )}
    </>
  );
  const echo = {
    title: t('pages.plantIdentity.delete.title'),
    echoLabel: t('pages.plantIdentity.delete.echo'),
    echoHelper: t('pages.plantIdentity.delete.echoHelp', { address: identity.public_slug }),
    confirmLabel: t('pages.plantIdentity.delete.confirm'),
  };

  if (isLightMode) {
    return (
      <AddressOnly
        {...echo}
        description={description}
        identity={identity}
        open={open}
        onClose={onClose}
        onDeleted={onDeleted}
        onOutdated={onOutdated}
      />
    );
  }
  return (
    <StepUpConfirmDialog
      {...echo}
      open={open}
      description={description}
      expectedEcho={identity.public_slug}
      stepUpAction="plant_identity_deletion"
      stepUpTarget={identity.key}
      testIdPrefix={DELETE_SURFACE}
      testIds={TEST_IDS}
      onCancel={onClose}
      onConfirm={async ({ echo: typed, password, code, token }) => {
        try {
          await deletePlantIdentity(identity.plant_instance_key, {
            confirm_slug: typed,
            current_password: password,
            step_up_code: code,
            step_up_token: token,
          });
        } catch (error) {
          if (!isProfileOutdated(error)) throw error;
          onOutdated();
          return;
        }
        onDeleted();
      }}
    />
  );
}

/** Light mode has one account without a password: nothing to confirm but the address. */
function AddressOnly({
  identity,
  open,
  title,
  description,
  echoLabel,
  echoHelper,
  confirmLabel,
  onClose,
  onDeleted,
  onOutdated,
}: Pick<DeleteProfileDialogProps, 'identity' | 'open' | 'onClose' | 'onDeleted' | 'onOutdated'> & {
  title: string;
  description: ReactNode;
  echoLabel: string;
  echoHelper: string;
  confirmLabel: string;
}) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const titleId = useId();
  const textId = useId();
  const [typed, setTyped] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    setTyped('');
    setError(null);
    onClose();
  };
  const confirm = async () => {
    setDeleting(true);
    setError(null);
    try {
      await deletePlantIdentity(identity.plant_instance_key, { confirm_slug: typed.trim() });
      onDeleted();
    } catch (err) {
      if (isProfileOutdated(err)) {
        onOutdated();
        return;
      }
      setError(profileErrorKey(err));
      setDeleting(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={deleting ? undefined : close}
      fullScreen={fullScreen}
      maxWidth="sm"
      fullWidth
      role="alertdialog"
      aria-labelledby={titleId}
      aria-describedby={textId}
      data-testid={TEST_IDS.dialog}
    >
      <DialogTitle id={titleId}>{title}</DialogTitle>
      <DialogContent>
        <DialogContentText id={textId} sx={{ whiteSpace: 'pre-line' }}>
          {description}
        </DialogContentText>
        <TextField
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          label={echoLabel}
          helperText={echoHelper}
          fullWidth
          autoFocus
          disabled={deleting}
          sx={{ mt: 2 }}
          slotProps={{
            htmlInput: { autoCapitalize: 'none', autoComplete: 'off', spellCheck: false },
          }}
          data-testid={TEST_IDS.echo}
        />
        {error && (
          <Alert severity="error" sx={{ mt: 2 }}>
            {t(error)}
          </Alert>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={close} disabled={deleting} sx={{ minHeight: 44 }}>
          {t('common.cancel')}
        </Button>
        <ServerButton
          color="error"
          variant="contained"
          onClick={() => void confirm()}
          disabled={typed.trim() !== identity.public_slug}
          loading={deleting}
          sx={{ minHeight: 44 }}
          data-testid={TEST_IDS.confirm}
        >
          {confirmLabel}
        </ServerButton>
      </DialogActions>
    </Dialog>
  );
}
