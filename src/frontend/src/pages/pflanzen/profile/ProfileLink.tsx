import { useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Avatar from '@mui/material/Avatar';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import FormControlLabel from '@mui/material/FormControlLabel';
import FormHelperText from '@mui/material/FormHelperText';
import Switch from '@mui/material/Switch';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogContentText from '@mui/material/DialogContentText';
import DialogTitle from '@mui/material/DialogTitle';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import ShareIcon from '@mui/icons-material/Share';
import AuthImage from '@/components/common/AuthImage';
import type { PlantIdentityPreview } from '@/api/types';
import { useNotification } from '@/hooks/useNotification';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { copyText } from '@/utils/copyText';
import ServerButton from './ServerButton';
import type { ShareLink } from './useShareLink';

/** What somebody pressed in the wizard: done as soon as the link is there. */
export type LinkWish = 'copy' | 'share';

interface ProfileLinkProps {
  link: ShareLink;
  onRetry: () => void;
  /**
   * Whether messengers may show name and picture (PS-UX-019). `null`: nothing to choose, everybody may find the
   * profile anyway.
   */
  messengers: boolean | null;
  preview: PlantIdentityPreview | null;
  name: string;
  wish: LinkWish | null;
  onWishDone: () => void;
  /** A switch of the profile is being saved. */
  isSwitching: boolean;
  /** Resolves to whether it was saved. */
  onMessengers: (allowed: boolean) => Promise<boolean>;
}

/** The link to pass on: copy it, hand it to the share sheet of the phone, or look at the page oneself. */
export default function ProfileLink({
  link,
  onRetry,
  messengers,
  preview,
  name,
  wish,
  onWishDone,
  isSwitching,
  onMessengers,
}: ProfileLinkProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const titleId = useId();
  const textId = useId();
  const [copyFailed, setCopyFailed] = useState(false);
  const [asking, setAsking] = useState(false);
  const [saving, setSaving] = useState(false);
  const fieldRef = useRef<HTMLInputElement>(null);
  const online = useOnlineStatus();
  const switchHelpId = useId();
  const url = link.state === 'ready' ? link.url : null;

  const copy = async () => {
    if (url === null) return;
    const copied = await copyText(url);
    setCopyFailed(!copied);
    if (copied) notification.success(t('pages.plantIdentity.link.copied'));
    else fieldRef.current?.select();
  };

  const handOver = async () => {
    if (url === null) return;
    if (typeof navigator.share !== 'function') return copy();
    try {
      await navigator.share({ title: t('pages.plantIdentity.link.shareText', { name }), url });
    } catch (error) {
      // Closed without choosing an app: nothing went wrong.
      if (error instanceof DOMException && error.name === 'AbortError') return;
      await copy();
    }
  };

  const share = () => {
    if (messengers === false) setAsking(true);
    else void handOver();
  };

  const saveMessengers = async (allowed: boolean) => {
    setSaving(true);
    const saved = await onMessengers(allowed);
    setSaving(false);
    return saved;
  };

  const answer = async (allowed: boolean) => {
    const mayGo = !allowed || (await saveMessengers(true));
    setAsking(false);
    if (mayGo) await handOver();
  };

  // The wizard saved for this; the link only exists now.
  const fulfilled = useRef(false);
  useEffect(() => {
    if (wish === null || url === null || fulfilled.current) return;
    fulfilled.current = true;
    if (wish === 'copy') void copy();
    else share();
    onWishDone();
  });

  const profile = preview?.profile;
  const kind = profile?.common_name ?? profile?.scientific_name;

  return (
    <Box data-testid="identity-link">
      <Typography component="h3" variant="subtitle1" sx={{ fontWeight: 600, mb: 1 }}>
        {t('pages.plantIdentity.link.title')}
      </Typography>
      {link.state === 'failed' ? (
        <Alert
          severity="error"
          action={
            <Button color="inherit" onClick={onRetry} sx={{ minHeight: 44, whiteSpace: 'nowrap' }}>
              {t('common.retry')}
            </Button>
          }
          sx={{ flexWrap: 'wrap', '& .MuiAlert-message': { flex: '1 1 180px' } }}
          data-testid="identity-link-failed"
        >
          {t('pages.plantIdentity.link.failed')}
        </Alert>
      ) : (
        <TextField
          value={url ?? ''}
          placeholder={t('pages.plantIdentity.link.loading')}
          label={t('pages.plantIdentity.link.label')}
          fullWidth
          inputRef={fieldRef}
          onFocus={(event) => event.target.select()}
          slotProps={{ htmlInput: { readOnly: true }, inputLabel: { shrink: true } }}
          data-testid="identity-link-url"
        />
      )}
      {copyFailed && (
        <Alert severity="warning" sx={{ mt: 1 }} data-testid="identity-copy-failed">
          {t('pages.plantIdentity.link.copyFailed')}
        </Alert>
      )}
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 1.5 }}>
        <Button
          variant="contained"
          startIcon={<ContentCopyIcon />}
          onClick={() => void copy()}
          disabled={url === null}
          sx={{ minHeight: 44 }}
          data-testid="identity-copy-link"
        >
          {t('pages.plantIdentity.link.copy')}
        </Button>
        <Button
          variant="outlined"
          startIcon={<ShareIcon />}
          onClick={share}
          disabled={url === null}
          sx={{ minHeight: 44 }}
          data-testid="identity-share"
        >
          {t('pages.plantIdentity.link.share')}
        </Button>
        {/* A document of its own, outside the router of the app (F-42). */}
        {url !== null && (
          <Button
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            startIcon={<OpenInNewIcon />}
            sx={{ minHeight: 44 }}
            data-testid="identity-open-profile"
          >
            {t('pages.plantIdentity.link.open')}
          </Button>
        )}
      </Box>

      {messengers !== null && (
        <Box sx={{ mt: 1 }}>
          <FormControlLabel
            control={
              <Switch
                checked={messengers}
                onChange={(_, allowed) => void saveMessengers(allowed)}
                slotProps={{ input: { 'aria-describedby': switchHelpId } }}
              />
            }
            disabled={saving || isSwitching || !online}
            label={t('pages.plantIdentity.messenger.switch')}
            sx={{ minHeight: 44 }}
            data-testid="identity-messenger-switch"
          />
          <FormHelperText id={switchHelpId} sx={{ mt: 0 }}>
            {t(
              online
                ? 'pages.plantIdentity.messenger.switchHelp'
                : 'common.pwa.requiresConnectivity',
            )}
          </FormHelperText>
        </Box>
      )}

      <Dialog
        open={asking}
        onClose={saving ? undefined : () => setAsking(false)}
        maxWidth="xs"
        fullWidth
        aria-labelledby={titleId}
        aria-describedby={textId}
        data-testid="identity-messenger-dialog"
      >
        <DialogTitle id={titleId}>{t('pages.plantIdentity.messenger.title')}</DialogTitle>
        <DialogContent>
          <DialogContentText id={textId}>
            {t('pages.plantIdentity.messenger.intro')} {t('pages.plantIdentity.messenger.where')}
          </DialogContentText>
          <Card
            variant="outlined"
            sx={{ display: 'flex', gap: 2, p: 1.5, mt: 2 }}
            data-testid="identity-messenger-card"
          >
            {preview?.member_avatar_url && (
              <Avatar variant="rounded" sx={{ width: 64, height: 64 }}>
                <AuthImage uri={preview.member_avatar_url} alt="" width="100%" height="100%" />
              </Avatar>
            )}
            <Box sx={{ minWidth: 0 }}>
              <Typography sx={{ fontWeight: 600, overflowWrap: 'anywhere' }}>
                {kind
                  ? `${profile?.display_name ?? name} · ${kind}`
                  : (profile?.display_name ?? name)}
              </Typography>
              {profile?.bio && (
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{
                    display: '-webkit-box',
                    WebkitLineClamp: 3,
                    WebkitBoxOrient: 'vertical',
                    overflow: 'hidden',
                    overflowWrap: 'anywhere',
                  }}
                >
                  {profile.bio}
                </Typography>
              )}
            </Box>
          </Card>
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
          <Button
            onClick={() => void answer(false)}
            disabled={saving}
            sx={{ minHeight: 44 }}
            data-testid="identity-messenger-no"
          >
            {t('pages.plantIdentity.messenger.no')}
          </Button>
          <ServerButton
            variant="contained"
            onClick={() => void answer(true)}
            loading={saving || isSwitching}
            sx={{ minHeight: 44 }}
            data-testid="identity-messenger-yes"
          >
            {t('pages.plantIdentity.messenger.yes')}
          </ServerButton>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
