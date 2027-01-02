import { useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Avatar from '@mui/material/Avatar';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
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
import type { PlantIdentityPreview, PlantShareLink } from '@/api/types';
import { useNotification } from '@/hooks/useNotification';
import { copyText } from '@/utils/copyText';

/** What somebody pressed in the wizard: done as soon as the link is there. */
export type LinkWish = 'copy' | 'share';

interface ProfileLinkProps {
  link: PlantShareLink & { url: string };
  /** Only a link with a secret part asks before a messenger may show name and picture (PS-UX-019). */
  asksAboutMessengers: boolean;
  preview: PlantIdentityPreview | null;
  name: string;
  wish: LinkWish | null;
  onWishDone: () => void;
  /** Lets messengers show name and picture. Resolves to whether it was saved. */
  onAllowMessengers: () => Promise<boolean>;
}

/** The link to pass on: copy it, hand it to the share sheet of the phone, or look at the page oneself. */
export default function ProfileLink({
  link,
  asksAboutMessengers,
  preview,
  name,
  wish,
  onWishDone,
  onAllowMessengers,
}: ProfileLinkProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const titleId = useId();
  const textId = useId();
  const [copyFailed, setCopyFailed] = useState(false);
  const [asking, setAsking] = useState(false);
  const [saving, setSaving] = useState(false);
  const fieldRef = useRef<HTMLInputElement>(null);
  const { url } = link;

  const copy = async () => {
    const copied = await copyText(url);
    setCopyFailed(!copied);
    if (copied) notification.success(t('pages.plantIdentity.link.copied'));
    else fieldRef.current?.select();
  };

  const handOver = async () => {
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
    if (asksAboutMessengers && !link.og_preview_enabled) setAsking(true);
    else void handOver();
  };

  const answer = async (allowed: boolean) => {
    if (allowed) {
      setSaving(true);
      const saved = await onAllowMessengers();
      setSaving(false);
      if (!saved) return;
    }
    setAsking(false);
    await handOver();
  };

  // The wizard saved for this; the link only exists now.
  const fulfilled = useRef(false);
  useEffect(() => {
    if (wish === null || fulfilled.current) return;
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
      <TextField
        value={url}
        label={t('pages.plantIdentity.link.label')}
        fullWidth
        inputRef={fieldRef}
        onFocus={(event) => event.target.select()}
        slotProps={{ htmlInput: { readOnly: true } }}
        data-testid="identity-link-url"
      />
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
          sx={{ minHeight: 44 }}
          data-testid="identity-copy-link"
        >
          {t('pages.plantIdentity.link.copy')}
        </Button>
        <Button
          variant="outlined"
          startIcon={<ShareIcon />}
          onClick={share}
          sx={{ minHeight: 44 }}
          data-testid="identity-share"
        >
          {t('pages.plantIdentity.link.share')}
        </Button>
        {/* A document of its own, outside the router of the app (F-42). */}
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
      </Box>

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
            {t('pages.plantIdentity.messenger.intro')}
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
          <Button
            variant="contained"
            onClick={() => void answer(true)}
            loading={saving}
            sx={{ minHeight: 44 }}
            data-testid="identity-messenger-yes"
          >
            {t('pages.plantIdentity.messenger.yes')}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
