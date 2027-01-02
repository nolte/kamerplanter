import { useCallback, useEffect, useId, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Collapse from '@mui/material/Collapse';
import Divider from '@mui/material/Divider';
import Typography from '@mui/material/Typography';
import EditIcon from '@mui/icons-material/Edit';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import VisibilityOffIcon from '@mui/icons-material/VisibilityOff';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import {
  getPlantShareLink,
  renewPlantIdentityLink,
  setPlantIdentityStatus,
  setPlantIdentityVisibility,
  updatePlantIdentity,
} from '@/api/endpoints/plantIdentity';
import type { PlantIdentity, PlantShareLink } from '@/api/types';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { useNotification } from '@/hooks/useNotification';
import { useStepUpResume } from '@/hooks/useStepUpReauth';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import AddressDialog from './AddressDialog';
import DeleteProfileDialog, { DELETE_SURFACE } from './DeleteProfileDialog';
import LevelDialog from './LevelDialog';
import { restrictionTextKey } from './LevelChoice';
import { isProfileOutdated, profileErrorKey } from './profileErrors';
import ProfileEditDialog from './ProfileEditDialog';
import ProfileLink, { type LinkWish } from './ProfileLink';
import ProfilePreviewCard from './ProfilePreviewCard';
import { textFieldKey } from './TextHintsDialog';
import { useProfilePreview } from './useProfilePreview';
import { useTextHints } from './useTextHints';

const CARD = 'pages.plantIdentity';

type OpenDialog = 'level' | 'edit' | 'address' | 'delete' | 'hide' | 'renew' | 'archive';

interface ProfileCardProps {
  identity: PlantIdentity;
  /** The plant left the garden: its profile stays as an archive and can still be hidden or deleted. */
  plantRemoved: boolean;
  /** From the wizard: what to do with the link, and why the level was not set. */
  wish: LinkWish | null;
  problem: string | null;
  onWishDone: () => void;
  onChanged: (identity: PlantIdentity) => void;
  onDeleted: () => void;
  /** What is stored differs from what is shown. */
  onOutdated: () => void;
}

/** A plant's profile for its garden: who sees it, the link, what is on it, and the three ways to end it. */
export default function ProfileCard({
  identity,
  plantRemoved,
  wish,
  problem,
  onWishDone,
  onChanged,
  onDeleted,
  onOutdated,
}: ProfileCardProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const { canEdit, canDelete } = useTenantPermissions();
  const resumesDeletion = useStepUpResume(DELETE_SURFACE);
  const moreId = useId();
  const levelTitleId = useId();
  const [open, setOpen] = useState<OpenDialog | null>(resumesDeletion ? 'delete' : null);
  const [moreOpen, setMoreOpen] = useState(resumesDeletion);
  const [busy, setBusy] = useState(false);
  const [noticeKey, setNoticeKey] = useState<string | null>(problem);
  const { askingAboutTexts, dialog: hintsDialog } = useTextHints();
  const { link, reloadLink } = useShareLink(identity, canEdit);

  const { visibility, effective_visibility: effective, status } = identity;
  const key = identity.plant_instance_key;
  const isShared = visibility !== 'internal';
  const isSeen = effective !== 'internal' && (status === 'active' || status === 'archived');
  const preview = useProfilePreview(key, isShared ? visibility : 'unlisted', {
    version: identity.updated_at,
  });
  const levelName = t(`enums.identityVisibility.${visibility}`);

  const close = () => setOpen(null);
  const changed = (next: PlantIdentity, message: string) => {
    setNoticeKey(null);
    close();
    notification.success(message);
    onChanged(next);
  };
  const reportFailure = (error: unknown) => {
    close();
    notification.error(t(profileErrorKey(error)));
    if (isProfileOutdated(error)) onOutdated();
  };
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } catch (error) {
      reportFailure(error);
    } finally {
      setBusy(false);
    }
  };

  const hide = () =>
    run(async () =>
      changed(await setPlantIdentityVisibility(key, 'internal', false), t(`${CARD}.hide.done`)),
    );
  const setStatus = (next: 'active' | 'archived', messageKey: string) =>
    run(async () => changed(await setPlantIdentityStatus(key, next), t(messageKey)));
  const renew = () =>
    run(async () => {
      await renewPlantIdentityLink(key);
      close();
      notification.success(t(`${CARD}.renew.done`));
      reloadLink();
    });
  const chooseAgain = () =>
    run(async () => {
      const next = await askingAboutTexts((confirmed) =>
        setPlantIdentityVisibility(key, visibility, identity.allow_indexing, confirmed),
      );
      if (next === null) setOpen('edit');
      else changed(next, t(`${CARD}.level.saved`, { level: levelName }));
    });
  const allowMessengers = async () => {
    try {
      const next = await askingAboutTexts((confirmed) =>
        updatePlantIdentity(key, { og_preview_enabled: true }, confirmed),
      );
      if (next === null) return false;
      onChanged(next);
      return true;
    } catch (error) {
      reportFailure(error);
      return false;
    }
  };

  const again = (label: string, testId: string) =>
    canEdit ? (
      <Button
        color="inherit"
        onClick={() => void chooseAgain()}
        disabled={busy}
        sx={{ minHeight: 44 }}
        data-testid={testId}
      >
        {t(label)}
      </Button>
    ) : undefined;

  const restriction = identity.visibility_restriction;
  const blockedKey = restrictionTextKey(restriction);
  const withheld = preview.data?.withheld_names ?? [];
  const previewText = !isShared ? 'would' : isSeen ? 'current' : 'garden';

  return (
    <Box sx={{ maxWidth: 640, display: 'grid', gap: 3 }} data-testid="identity-card">
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
        <Typography component="h2" variant="h5" sx={{ overflowWrap: 'anywhere', mr: 1 }}>
          {identity.display_name}
        </Typography>
        <Chip label={levelName} data-testid="identity-level-chip" />
        {(status === 'paused' || status === 'archived') && (
          <Chip
            label={t(`${CARD}.status.${status}`)}
            variant="outlined"
            data-testid="identity-status-chip"
          />
        )}
      </Box>

      <Notices>
        {noticeKey && (
          <Alert
            severity="warning"
            onClose={() => setNoticeKey(null)}
            data-testid="identity-not-published"
          >
            {t(noticeKey)}
          </Alert>
        )}
        {status === 'suspended' && (
          <Alert severity="error" data-testid="identity-suspended-banner">
            {t(`${CARD}.notice.suspended`)}
          </Alert>
        )}
        {status === 'archived' && (
          <Alert severity="info" data-testid="identity-archive-banner">
            {identity.status_reason === 'plant_removed' || plantRemoved
              ? t(`${CARD}.notice.plantRemoved`, { name: identity.display_name })
              : t(`${CARD}.notice.${isSeen ? 'archived' : 'archivedInternal'}`)}
          </Alert>
        )}
        {status === 'paused' && (
          <Alert
            severity="warning"
            action={
              canEdit && (
                <Button
                  color="inherit"
                  onClick={() => void setStatus('active', `${CARD}.paused.undone`)}
                  disabled={busy}
                  sx={{ minHeight: 44 }}
                >
                  {t(`${CARD}.notice.resume`)}
                </Button>
              )
            }
            data-testid="identity-paused-banner"
          >
            {t(`${CARD}.notice.paused`)}
          </Alert>
        )}
        {isShared && blockedKey && (
          <Alert severity="warning" data-testid="identity-restricted">
            {t(`${CARD}.notice.disabled`, { level: levelName })} {t(blockedKey)}
          </Alert>
        )}
        {isShared && restriction === 'not_confirmed' && (
          <Alert
            severity="warning"
            action={again(`${CARD}.notice.confirm`, 'identity-confirm-level')}
            data-testid="identity-not-confirmed"
          >
            {t(`${CARD}.notice.notConfirmed`, { level: levelName })}
          </Alert>
        )}
        {isShared && restriction === null && withheld.length > 0 && (
          <Alert
            severity="warning"
            action={again(`${CARD}.notice.checkNames`, 'identity-check-names')}
            data-testid="identity-withheld-names"
          >
            {t(`${CARD}.notice.withheld`, {
              names: withheld.map((field) => t(textFieldKey(field))).join(', '),
            })}
          </Alert>
        )}
      </Notices>

      <Box component="section">
        <Typography component="h3" variant="subtitle1" sx={{ fontWeight: 600 }}>
          {t(`${CARD}.preview.title`)}
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
          {t(`${CARD}.preview.${preview.data?.profile === null ? 'garden' : previewText}`)}
        </Typography>
        <ProfilePreviewCard
          preview={preview}
          language={identity.language}
          instead={{
            display_name: identity.display_name,
            bio: identity.bio,
            ambience_text: identity.ambience_text,
            origin_text: identity.origin_text,
            links: identity.links,
          }}
        />
        {canEdit && (
          <Button
            startIcon={<EditIcon />}
            onClick={() => setOpen('edit')}
            sx={{ mt: 1, minHeight: 44 }}
            data-testid="identity-edit"
          >
            {t(`${CARD}.card.edit`)}
          </Button>
        )}
      </Box>

      <Box component="section" aria-labelledby={levelTitleId}>
        <Typography id={levelTitleId} component="h3" variant="subtitle1" sx={{ fontWeight: 600 }}>
          {t(`${CARD}.level.title`)}
        </Typography>
        <Typography sx={{ mt: 0.5 }}>{levelName}</Typography>
        <Typography variant="body2" color="text.secondary">
          {t(`${CARD}.level.${visibility}`)}
        </Typography>
        {canEdit && (
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 1 }}>
            <Button
              variant="outlined"
              onClick={() => setOpen('level')}
              sx={{ minHeight: 44 }}
              data-testid="identity-change-level"
            >
              {t(`${CARD}.level.change`)}
            </Button>
            {isShared && (
              <Button
                variant="outlined"
                startIcon={<VisibilityOffIcon />}
                onClick={() => setOpen('hide')}
                sx={{ minHeight: 44 }}
                data-testid="identity-hide"
              >
                {t(`${CARD}.card.hide`)}
              </Button>
            )}
          </Box>
        )}
        {canEdit && isShared && (
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
            {t(`${CARD}.card.hideHelp`)}
          </Typography>
        )}
      </Box>

      {canEdit && isShared && link !== null && (
        <Box component="section">
          {isSeen && link.url !== null ? (
            <ProfileLink
              link={{ ...link, url: link.url }}
              asksAboutMessengers={visibility === 'unlisted'}
              preview={preview.data}
              name={identity.display_name}
              wish={wish}
              onWishDone={onWishDone}
              onAllowMessengers={allowMessengers}
            />
          ) : (
            <Typography variant="body2" data-testid="identity-no-link">
              {t(`${CARD}.link.none`)}
            </Typography>
          )}
        </Box>
      )}

      {canEdit && (
        <Box>
          <Divider />
          <Button
            onClick={() => setMoreOpen((shown) => !shown)}
            aria-expanded={moreOpen}
            aria-controls={moreId}
            endIcon={<ExpandMoreIcon sx={{ transform: moreOpen ? 'rotate(180deg)' : undefined }} />}
            sx={{ mt: 1, minHeight: 44 }}
            data-testid="identity-more"
          >
            {t(`${CARD}.card.more`)}
          </Button>
          <Collapse in={moreOpen} id={moreId} unmountOnExit>
            <Action
              help={t(`${CARD}.address.help`)}
              label={t(`${CARD}.address.action`)}
              onClick={() => setOpen('address')}
              data-testid="identity-change-address"
            >
              <Typography sx={{ overflowWrap: 'anywhere' }}>
                {t(`${CARD}.address.label`)}: {identity.public_slug}
              </Typography>
            </Action>
            {visibility === 'unlisted' && (
              <Action
                help={t(`${CARD}.renew.help`)}
                label={t(`${CARD}.renew.action`)}
                onClick={() => setOpen('renew')}
                data-testid="identity-link-rotate"
              />
            )}
            {(status === 'active' || status === 'paused') && (
              <Action
                help={t(`${CARD}.card.archiveHelp`)}
                label={t(`${CARD}.card.archive`)}
                onClick={() => setOpen('archive')}
                data-testid="identity-archive"
              />
            )}
            {status === 'archived' && !plantRemoved && (
              <Action
                label={t(`${CARD}.card.unarchive`)}
                onClick={() => void setStatus('active', `${CARD}.archive.undone`)}
                disabled={busy}
                data-testid="identity-unarchive"
              />
            )}
            <Action
              help={t(canDelete ? `${CARD}.card.deleteHelp` : `${CARD}.card.deleteLead`)}
              label={t(`${CARD}.card.delete`)}
              onClick={() => setOpen('delete')}
              disabled={!canDelete}
              color="error"
              data-testid="identity-delete"
            />
          </Collapse>
        </Box>
      )}

      {open === 'level' && (
        <LevelDialog
          identity={identity}
          onClose={close}
          onSaved={(next) =>
            changed(
              next,
              t(`${CARD}.level.saved`, { level: t(`enums.identityVisibility.${next.visibility}`) }),
            )
          }
        />
      )}
      {open === 'edit' && (
        <ProfileEditDialog
          identity={identity}
          onClose={close}
          onSaved={(next) => changed(next, t(`${CARD}.edit.saved`))}
        />
      )}
      {open === 'address' && (
        <AddressDialog
          identity={identity}
          onClose={close}
          onSaved={(next) => changed(next, t(`${CARD}.address.saved`))}
        />
      )}
      <ConfirmDialog
        open={open === 'hide'}
        title={t(`${CARD}.hide.title`)}
        message={t(`${CARD}.hide.message`)}
        confirmLabel={t(`${CARD}.card.hide`)}
        onConfirm={() => void hide()}
        onCancel={close}
        loading={busy}
      />
      <ConfirmDialog
        open={open === 'renew'}
        title={t(`${CARD}.renew.title`)}
        message={t(`${CARD}.renew.message`)}
        confirmLabel={t(`${CARD}.renew.action`)}
        onConfirm={() => void renew()}
        onCancel={close}
        loading={busy}
      />
      <ConfirmDialog
        open={open === 'archive'}
        title={t(`${CARD}.archive.title`)}
        message={t(`${CARD}.archive.message`)}
        confirmLabel={t(`${CARD}.card.archive`)}
        onConfirm={() => void setStatus('archived', `${CARD}.archive.done`)}
        onCancel={close}
        loading={busy}
      />
      {canDelete && (
        <DeleteProfileDialog
          identity={identity}
          open={open === 'delete'}
          onClose={close}
          onDeleted={() => {
            close();
            notification.success(t(`${CARD}.delete.done`));
            onDeleted();
          }}
          onHideInstead={isShared ? () => setOpen('hide') : null}
        />
      )}
      {hintsDialog}
    </Box>
  );
}

/** One live region for all of them: a state that changes is read out. */
function Notices({ children }: { children: ReactNode }) {
  return (
    <Box
      role="status"
      sx={{
        display: 'grid',
        gap: 1,
        '&:empty': { display: 'none' },
        // On a phone the button goes below the text instead of squeezing it.
        '& .MuiAlert-root': { flexWrap: 'wrap' },
        '& .MuiAlert-message': { flex: '1 1 240px' },
      }}
    >
      {children}
    </Box>
  );
}

function Action({
  label,
  help,
  onClick,
  disabled,
  color,
  children,
  'data-testid': testId,
}: {
  label: string;
  help?: string;
  onClick: () => void;
  disabled?: boolean;
  color?: 'error';
  children?: ReactNode;
  'data-testid': string;
}) {
  return (
    <Box sx={{ py: 1.5 }}>
      {children}
      <Button
        variant="outlined"
        color={color}
        onClick={onClick}
        disabled={disabled}
        sx={{ minHeight: 44 }}
        data-testid={testId}
      >
        {label}
      </Button>
      {help && (
        <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
          {help}
        </Typography>
      )}
    </Box>
  );
}

/** The link for those who may pass it on; read again whenever the profile changed. */
function useShareLink(identity: PlantIdentity, allowed: boolean) {
  const { t } = useTranslation();
  const notification = useNotification();
  const beginLoad = useAbortableLoad();
  const [link, setLink] = useState<PlantShareLink | null>(null);
  const {
    plant_instance_key: key,
    updated_at: version,
    effective_visibility: effective,
  } = identity;

  const reloadLink = useCallback(async () => {
    if (!allowed) return;
    const ticket = beginLoad();
    try {
      const found = await getPlantShareLink(key, ticket.signal);
      if (ticket.isCurrent()) setLink(found);
    } catch (error) {
      if (ticket.isCurrent()) notification.error(t(profileErrorKey(error)));
    }
  }, [allowed, beginLoad, key, notification, t]);

  useEffect(() => {
    void reloadLink();
  }, [reloadLink, version, effective]);

  return { link, reloadLink: () => void reloadLink() };
}
